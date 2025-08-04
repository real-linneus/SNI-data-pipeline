#!/usr/bin/env python3
"""
Company Website Finder for Swedish Landscape Companies
Finds company websites using Google search with landscape-specific patterns.
"""

import requests
from bs4 import BeautifulSoup
import pandas as pd
import time
import random
import re
import logging
from urllib.parse import urlparse, quote
from typing import Dict, List, Optional, Tuple
import json

class CompanyWebsiteFinder:
    def __init__(self):
        self.setup_logging()
        
        # User agents to rotate
        self.user_agents = [
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        ]
        
        # Landscape-specific search patterns
        self.landscape_search_patterns = [
            '"{company}" trädgård sverige',
            '"{company}" landskapsarkitektur',
            '"{company}" grönytor sverige',
            '"{company}" trädvård',
            '"{company}" parkskötsel',
            '"{company}" sverige site:.se'
        ]
        
        # Alternative approach: try guessing common domain patterns
        self.domain_patterns = [
            '{company_clean}.se',
            '{company_clean}.com',
            '{company_clean}tradgard.se',
            '{company_clean}landskap.se',
            'www.{company_clean}.se',
            'www.{company_clean}.com'
        ]
        
        # Landscape business keywords for validation
        self.landscape_keywords = [
            'trädgård', 'landskapsarkitektur', 'grönytor', 'parkskötsel', 'träd',
            'plantering', 'klippning', 'underhåll', 'rabatt', 'anläggning',
            'trädvård', 'beskärning', 'park', 'gräsmatta', 'buskar',
            'landscape', 'garden', 'greenery', 'maintenance'
        ]
        
        # Words to exclude (not landscape companies)
        self.exclude_keywords = [
            'facebook.com', 'instagram.com', 'linkedin.com', 'youtube.com',
            'allabolag.se', 'ratsit.se', 'merinfo.se', 'hitta.se',
            'eniro.se', 'wikipedia.org', 'proff.se', 'retriever.se'
        ]
        
        self.session = requests.Session()
        self.request_count = 0
        self.last_request_time = 0
        
    def setup_logging(self):
        """Setup logging configuration."""
        # Create logs directory path
        from pathlib import Path
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "website_finder.log"
        log_file.parent.mkdir(exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def rate_limit(self):
        """Implement rate limiting to avoid being blocked."""
        min_delay = 5.0  # Minimum 5 seconds between requests
        max_delay = 10.0  # Maximum 10 seconds
        
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        
        if time_since_last < min_delay:
            sleep_time = min_delay - time_since_last + random.uniform(0, max_delay - min_delay)
            self.logger.debug(f"Rate limiting: sleeping for {sleep_time:.2f} seconds")
            time.sleep(sleep_time)
        
        self.last_request_time = time.time()
        self.request_count += 1
    
    def get_random_headers(self) -> Dict[str, str]:
        """Get random headers to avoid detection."""
        return {
            'User-Agent': random.choice(self.user_agents),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5,sv;q=0.3',
            'Accept-Encoding': 'gzip, deflate',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        }
    
    def clean_company_name(self, name: str) -> str:
        """Clean company name for search."""
        if pd.isna(name) or name == '':
            return ''
        
        # Remove common Swedish company suffixes for search
        name = str(name).strip()
        
        # Remove AB, HB, KB etc at the end
        suffixes = [' AB', ' HB', ' KB', ' Aktiebolag', ' Handelsbolag', ' Kommanditbolag']
        for suffix in suffixes:
            if name.upper().endswith(suffix.upper()):
                name = name[:-len(suffix)].strip()
        
        return name
    
    def search_google(self, query: str) -> List[str]:
        """Search Google and extract URLs from results."""
        self.rate_limit()
        
        try:
            encoded_query = quote(query)
            url = f"https://www.google.com/search?q={encoded_query}&num=10&hl=sv&gl=se"
            
            headers = self.get_random_headers()
            response = self.session.get(url, headers=headers, timeout=10)
            response.raise_for_status()
            
            # Debug: Save response for inspection if no results
            html_content = response.text
            
            # Check if we got CAPTCHA or blocked
            if 'captcha' in html_content.lower() or 'unusual traffic' in html_content.lower():
                self.logger.warning("Google CAPTCHA detected - may be rate limited")
                return []
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Extract URLs from search results
            urls = []
            
            # Look for result links in various Google result formats
            selectors = [
                'div.yuRUbf a',  # Standard results
                'div.tF2Cxc a',  # Alternative format  
                'div.r a',       # Older format
                'h3 a',          # Header links
                'div.g a'        # Generic result links
            ]
            
            for selector in selectors:
                links = soup.select(selector)
                self.logger.debug(f"Selector '{selector}' found {len(links)} links")
                for link in links:
                    href = link.get('href')
                    if href:
                        # Clean up href if it contains redirect info
                        if href.startswith('/url?q='):
                            href = href.split('/url?q=')[1].split('&')[0]
                        
                        if href.startswith('http') and 'google.com' not in href:
                            urls.append(href)
                            self.logger.debug(f"Added URL: {href}")
                
                if urls:  # If we found results with this selector, stop
                    break
            
            # If no URLs found, save HTML for debugging
            if not urls:
                with open('debug_google_response.html', 'w', encoding='utf-8') as f:
                    f.write(html_content)
                self.logger.warning(f"No URLs found for query '{query}'. Saved response to debug_google_response.html")
            
            self.logger.info(f"Found {len(urls)} URLs for query: {query}")
            return urls[:5]  # Return top 5 results
            
        except Exception as e:
            self.logger.error(f"Error searching Google for '{query}': {e}")
            return []
    
    def validate_url(self, url: str) -> bool:
        """Check if URL is accessible."""
        try:
            response = requests.head(url, timeout=5, allow_redirects=True)
            return response.status_code == 200
        except:
            return False
    
    def guess_domain_urls(self, company_name: str) -> List[str]:
        """Try to guess company domain based on name patterns."""
        if not company_name:
            return []
        
        # Create a clean version for domain guessing
        company_clean = self.clean_company_name(company_name).lower()
        company_clean = re.sub(r'[^a-zA-Z0-9åäöÅÄÖ]', '', company_clean)  # Remove special chars
        company_clean = company_clean.replace('å', 'a').replace('ä', 'a').replace('ö', 'o')
        company_clean = company_clean.replace('Å', 'A').replace('Ä', 'A').replace('Ö', 'O')
        
        # Try different domain patterns
        possible_urls = []
        for pattern in self.domain_patterns:
            domain = pattern.format(company_clean=company_clean)
            
            # Try both http and https
            for protocol in ['https://', 'http://']:
                url = protocol + domain
                possible_urls.append(url)
        
        # Filter to only working URLs
        working_urls = []
        for url in possible_urls:
            if self.validate_url(url):
                working_urls.append(url)
                self.logger.info(f"Found working domain guess: {url}")
        
        return working_urls
    
    def score_website(self, url: str, company_name: str) -> Tuple[int, str]:
        """Score a website for relevance to the landscape company."""
        score = 0
        reasons = []
        
        try:
            # Parse URL for domain analysis
            parsed = urlparse(url)
            domain = parsed.netloc.lower()
            
            # Exclude unwanted sites
            for exclude in self.exclude_keywords:
                if exclude in domain:
                    return -10, f"Excluded: {exclude}"
            
            # Domain scoring
            if '.se' in domain:
                score += 10
                reasons.append("+10 Swedish domain")
            
            company_clean = self.clean_company_name(company_name).lower()
            company_words = company_clean.split()
            
            # Check if company name appears in domain
            for word in company_words:
                if len(word) > 3 and word in domain:
                    score += 5
                    reasons.append(f"+5 Company word '{word}' in domain")
            
            # HTTPS bonus
            if url.startswith('https'):
                score += 3
                reasons.append("+3 HTTPS")
            
            # Try to fetch and analyze content (with timeout)
            try:
                response = requests.get(url, timeout=8, headers=self.get_random_headers())
                if response.status_code == 200:
                    content = response.text.lower()
                    
                    # Check for landscape keywords in content
                    keyword_count = 0
                    for keyword in self.landscape_keywords:
                        if keyword in content:
                            keyword_count += 1
                    
                    if keyword_count >= 2:
                        score += 8
                        reasons.append(f"+8 Multiple landscape keywords ({keyword_count})")
                    elif keyword_count == 1:
                        score += 4
                        reasons.append("+4 One landscape keyword")
                    
                    # Check for contact information
                    if any(contact in content for contact in ['kontakt', 'contact', 'telefon', 'email', '@']):
                        score += 2
                        reasons.append("+2 Contact information")
                
            except requests.exceptions.Timeout:
                reasons.append("Content analysis timeout")
            except Exception as e:
                reasons.append(f"Content analysis error: {str(e)[:50]}")
            
            return score, "; ".join(reasons)
            
        except Exception as e:
            return 0, f"Scoring error: {e}"
    
    def find_company_website(self, company_name: str, company_data: Dict) -> Dict:
        """Find the best website for a company."""
        if not company_name or pd.isna(company_name):
            return {'website_url': '', 'confidence_score': 0, 'search_method': 'no_name', 'notes': 'No company name provided'}
        
        self.logger.info(f"Searching for website: {company_name}")
        
        clean_name = self.clean_company_name(company_name)
        best_url = ''
        best_score = -999
        best_method = ''
        all_results = []
        
        # First try domain guessing (faster and avoids Google blocking)
        self.logger.debug("Trying domain guessing...")
        guessed_urls = self.guess_domain_urls(company_name)
        
        for url in guessed_urls:
            score, reasons = self.score_website(url, company_name)
            all_results.append({
                'url': url,
                'score': score + 5,  # Bonus for direct domain hit
                'pattern': 'domain_guess',
                'reasons': f"Domain guess: {reasons}"
            })
            
            if score + 5 > best_score:
                best_score = score + 5
                best_url = url
                best_method = 'domain_guess'
        
        # If domain guessing didn't find a good result, try Google search
        if best_score < 15:
            self.logger.debug("Domain guessing insufficient, trying Google search...")
            # Try different search patterns
            for i, pattern in enumerate(self.landscape_search_patterns):
                query = pattern.format(company=clean_name)
                self.logger.debug(f"Trying search pattern {i+1}: {query}")
                
                urls = self.search_google(query)
                
                for url in urls:
                    score, reasons = self.score_website(url, company_name)
                    all_results.append({
                        'url': url,
                        'score': score,
                        'pattern': i+1,
                        'reasons': reasons
                    })
                    
                    if score > best_score:
                        best_score = score
                        best_url = url
                        best_method = f'google_pattern_{i+1}'
                
                # If we found a good result (score > 15), stop searching
                if best_score > 15:
                    self.logger.info(f"Found high-confidence website: {best_url} (score: {best_score})")
                    break
                
                # Small delay between patterns
                time.sleep(1)
        
        # Determine confidence based on score
        if best_score >= 20:
            confidence = 90
        elif best_score >= 15:
            confidence = 80
        elif best_score >= 10:
            confidence = 70
        elif best_score >= 5:
            confidence = 60
        elif best_score >= 0:
            confidence = 40
        else:
            confidence = 0
        
        result = {
            'website_url': best_url,
            'confidence_score': confidence,
            'raw_score': best_score,
            'search_method': best_method,
            'all_results': all_results,
            'notes': f"Best: {all_results[0]['reasons'] if all_results else 'No results found'}"
        }
        
        self.logger.info(f"Result for {company_name}: {best_url} (confidence: {confidence}%)")
        return result
    
    def process_companies(self, companies_df: pd.DataFrame, start_index: int = 0, max_companies: int = None) -> pd.DataFrame:
        """Process a dataframe of companies to find their websites."""
        self.logger.info(f"Processing {len(companies_df)} companies starting from index {start_index}")
        
        results = []
        processed_count = 0
        
        # Slice the dataframe if needed
        if max_companies:
            end_index = min(start_index + max_companies, len(companies_df))
            process_df = companies_df.iloc[start_index:end_index]
        else:
            process_df = companies_df.iloc[start_index:]
        
        for idx, row in process_df.iterrows():
            try:
                # Use the cleaned company name if available, otherwise use SCB name
                company_name = row.get('organisationsnamn_bv_ren', row.get('namn_scb', ''))
                
                result = self.find_company_website(company_name, row.to_dict())
                
                # Add company info to result
                result.update({
                    'organisationsnummer': row['organisationsnummer'],
                    'company_name': company_name,
                    'postort': row.get('postort', ''),
                    'sni_kod_1': row.get('sni_kod_1', '')
                })
                
                results.append(result)
                processed_count += 1
                
                # Progress logging
                if processed_count % 10 == 0:
                    success_rate = len([r for r in results if r['confidence_score'] > 50]) / len(results) * 100
                    self.logger.info(f"Processed {processed_count}/{len(process_df)} companies. Success rate: {success_rate:.1f}%")
                
                # Save intermediate results every 50 companies
                if processed_count % 50 == 0:
                    temp_df = pd.DataFrame(results)
                    temp_df.to_csv(f'temp_results_{start_index}_{processed_count}.csv', index=False, encoding='utf-8-sig')
                    self.logger.info(f"Saved intermediate results to temp_results_{start_index}_{processed_count}.csv")
                
            except Exception as e:
                self.logger.error(f"Error processing company {row.get('organisationsnummer', 'unknown')}: {e}")
                results.append({
                    'organisationsnummer': row.get('organisationsnummer', ''),
                    'company_name': row.get('organisationsnamn_bv_ren', row.get('namn_scb', '')),
                    'website_url': '',
                    'confidence_score': 0,
                    'search_method': 'error',
                    'notes': f'Error: {str(e)[:100]}'
                })
        
        self.logger.info(f"Completed processing {processed_count} companies")
        return pd.DataFrame(results)

def main():
    """Test the website finder with a small batch."""
    finder = CompanyWebsiteFinder()
    
    # Load landscape companies
    try:
        df = pd.read_csv('landscape_companies_sni81300.csv', dtype=str)
        print(f"Loaded {len(df)} landscape companies")
        
        # Process first 20 companies for testing
        test_results = finder.process_companies(df, start_index=0, max_companies=20)
        
        # Save results
        test_results.to_csv('landscape_websites_test.csv', index=False, encoding='utf-8-sig')
        print(f"Saved test results for {len(test_results)} companies to landscape_websites_test.csv")
        
        # Show summary
        success_count = len(test_results[test_results['confidence_score'] > 50])
        print(f"Success rate: {success_count}/{len(test_results)} ({success_count/len(test_results)*100:.1f}%)")
        
        # Show top results
        print("\nTop results:")
        top_results = test_results.nlargest(5, 'confidence_score')
        for _, row in top_results.iterrows():
            print(f"  {row['company_name']}: {row['website_url']} (confidence: {row['confidence_score']}%)")
        
    except FileNotFoundError:
        print("Error: landscape_companies_sni81300.csv not found. Run the filtering script first.")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()