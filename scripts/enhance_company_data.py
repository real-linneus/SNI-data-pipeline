#!/usr/bin/env python3
"""
Company Data Enhancement Script
Enriches Swedish arborist company data with contact information and specific services
through ethical web scraping.

Usage: python enhance_company_data.py <input_csv_file>
"""

import pandas as pd
import requests
from bs4 import BeautifulSoup
import re
import time
import logging
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import sys
from urllib.parse import quote_plus, urljoin, urlparse
import random
from geocoder import SwedishGeocoder

class CompanyDataEnhancer:
    def __init__(self):
        self.setup_logging()
        
        # Initialize geocoder
        self.geocoder = SwedishGeocoder()
        
        # Service keywords for classification
        self.service_keywords = {
            'trädfällning': ['trädfällning', 'fällning', 'trädfall', 'trädfälling'],
            'stubbfräsning': ['stubbfräsning', 'stubb', 'stubbar', 'stubbfräs'],
            'beskärning': ['beskärning', 'trimning', 'klippning', 'gallring', 'toppning'],
            'häckklippning': ['häckklippning', 'häck', 'häckar', 'buskklippning', 'häckbeskärning'],
            'kostnadsfri_offert': ['kostnadsfri offert', 'gratis offert', 'kostnadsfritt', 'kostnadsfri konsultation', 'fri offert', 'offert utan kostnad']
        }
        
        # Headers for web requests
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'sv-SE,sv;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        }
        
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        self.stats = {
            'companies_processed': 0,
            'websites_found': 0,
            'emails_found': 0,
            'phones_found': 0,
            'services_classified': 0,
            'failed_searches': 0,
            'addresses_geocoded': 0,
            'geocoding_failed': 0
        }
    
    def setup_logging(self):
        """Setup logging configuration."""
        # Create logs directory path
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "company_enhancement.log"
        log_file.parent.mkdir(exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def respect_rate_limit(self, base_delay: float = 0.3):
        """Add respectful delay between requests."""
        delay = base_delay + random.uniform(0.1, 0.3)
        self.logger.debug(f"Rate limiting: waiting {delay:.1f} seconds")
        time.sleep(delay)
    
    def extract_emails(self, text: str) -> List[str]:
        """Extract email addresses from text."""
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        emails = re.findall(email_pattern, text)
        
        # Filter out common non-business emails
        filtered_emails = []
        exclude_patterns = ['noreply', 'no-reply', 'donotreply', 'test', 'example']
        
        for email in emails:
            if not any(pattern in email.lower() for pattern in exclude_patterns):
                filtered_emails.append(email.lower())
        
        return list(set(filtered_emails))  # Remove duplicates
    
    def extract_phone_numbers(self, text: str) -> List[str]:
        """Extract Swedish phone numbers from text."""
        # More comprehensive Swedish phone number patterns
        patterns = [
            # Full international format
            r'\+46[\s-]?[1-9]\d{1,2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}',
            # National format starting with 0
            r'\b0[1-9]\d{1,2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b',
            # Mobile numbers
            r'\b(?:\+46[\s-]?|0)7[0-9][\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b',
            # Stockholm area (08)
            r'\b(?:\+46[\s-]?|0)8[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b',
            # General pattern
            r'\b(?:\+46[\s-]?|0)\d{2,3}[\s-]?\d{2,3}[\s-]?\d{2}[\s-]?\d{2}\b',
            # Simple 10-digit pattern
            r'\b\d{3}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b'
        ]
        
        phone_numbers = []
        for pattern in patterns:
            matches = re.findall(pattern, text)
            phone_numbers.extend(matches)
        
        # Clean and validate phone numbers
        cleaned_phones = []
        for phone in phone_numbers:
            # Remove all non-digit characters except +
            cleaned = re.sub(r'[^\d+]', '', phone)
            
            # Swedish phone numbers should be 8-12 digits (including country code)
            if 8 <= len(cleaned) <= 12:
                # Skip obviously invalid numbers (like years, IDs, etc.)
                if not re.match(r'^(19|20)\d{2}$', cleaned) and not re.match(r'^\d{6,8}$', cleaned):
                    cleaned_phones.append(cleaned)
        
        return list(set(cleaned_phones))  # Remove duplicates
    
    def classify_services(self, text: str) -> Dict[str, bool]:
        """Classify what services a company offers based on text analysis."""
        if not text:
            return {service: False for service in self.service_keywords.keys()}
        
        text_lower = text.lower()
        services = {}
        
        for service, keywords in self.service_keywords.items():
            found = any(keyword in text_lower for keyword in keywords)
            services[service] = found
        
        return services
    
    def extract_actual_url_from_duckduckgo(self, redirect_url: str) -> Optional[str]:
        """Extract the actual target URL from DuckDuckGo redirect URL."""
        try:
            # Look for the actual URL in the redirect
            if 'uddg=' in redirect_url:
                # Extract URL after uddg=
                encoded_url = redirect_url.split('uddg=')[1].split('&')[0]
                from urllib.parse import unquote
                actual_url = unquote(encoded_url)
                
                # Clean up and validate
                if actual_url.startswith('http') and '.se' in actual_url:
                    return actual_url
            
            # Also check for ad_domain parameter which often contains the target domain
            if 'ad_domain%3D' in redirect_url:
                domain_match = re.search(r'ad_domain%3D([^%&]+)', redirect_url)
                if domain_match:
                    domain = domain_match.group(1)
                    if domain and '.se' in domain:
                        return f"https://www.{domain}"
            
            return None
            
        except Exception as e:
            self.logger.debug(f"Error extracting URL from redirect: {e}")
            return None
    
    
    def construct_potential_websites(self, company_name: str) -> List[str]:
        """Generate potential website URLs based on company name with liberal matching."""
        potential_urls = []
        
        # Original name variations
        variations = []
        
        # Clean base name and convert Swedish characters
        clean_name = company_name.lower()
        # Convert Swedish characters to ASCII equivalents
        clean_name = clean_name.replace('å', 'a').replace('ä', 'a').replace('ö', 'o')
        clean_name = re.sub(r'[^\w\s]', '', clean_name)
        clean_name = re.sub(r'\s+', '', clean_name)
        
        # Remove common company suffixes
        base_name = clean_name.replace('ab', '').replace('aktiebolag', '').replace('sweden', '').strip()
        
        variations.append(base_name)
        variations.append(clean_name)
        
        # Handle specific cases and common patterns
        original_words = company_name.lower().split()
        
        # Convert Swedish characters in words and clean them
        def clean_word(word):
            word = word.replace('å', 'a').replace('ä', 'a').replace('ö', 'o')
            return re.sub(r'[^\w]', '', word)
        
        # Try just the first word if it's meaningful
        if len(original_words) > 0 and len(original_words[0]) > 4:
            variations.append(clean_word(original_words[0]))
        
        # Try combining first two words
        if len(original_words) >= 2:
            two_words = clean_word(original_words[0]) + clean_word(original_words[1])
            variations.append(two_words)
        
        # For "Garden Inspiration Sweden AB" -> "gardeninspiration"
        if len(original_words) >= 2:
            combined = ''.join([clean_word(word) for word in original_words[:3] if word not in ['ab', 'sweden', 'aktiebolag']])
            if len(combined) > 3:
                variations.append(combined)
        
        # Try without common words
        filtered_words = [word for word in original_words if word not in ['ab', 'sweden', 'aktiebolag', 'konsult', 'service']]
        if len(filtered_words) >= 1:
            variations.append(''.join([clean_word(word) for word in filtered_words]))
        
        # Generate URLs for each variation
        for variation in variations:
            if len(variation) > 2:  # More liberal length check
                potential_urls.extend([
                    f"https://www.{variation}.se",
                    f"https://{variation}.se",
                    f"https://www.{variation}.com",
                    f"https://{variation}.com",
                    f"https://www.{variation}.net",
                    f"https://{variation}.net"
                ])
        
        # Remove duplicates while preserving order
        seen = set()
        unique_urls = []
        for url in potential_urls:
            if url not in seen:
                seen.add(url)
                unique_urls.append(url)
        
        return unique_urls[:20]  # Limit to top 20 to avoid excessive requests
    
    def verify_website(self, url: str, company_name: str) -> bool:
        """Verify if a URL is a valid company website."""
        try:
            self.respect_rate_limit(0.5)
            
            response = self.session.get(url, timeout=5)
            if response.status_code != 200:
                return False
            
            soup = BeautifulSoup(response.content, 'html.parser')
            text_content = soup.get_text().lower()
            
            # Check if the company name appears on the website
            company_words = company_name.lower().split()
            company_words = [word for word in company_words if len(word) > 3 and word not in ['ab', 'aktiebolag']]
            
            if not company_words:
                return True  # If no meaningful words, assume it's valid
            
            # Check if any company words appear on the site
            for word in company_words:
                if word in text_content:
                    return True
            
            # Check for arborist-related content
            arborist_keywords = ['trädfällning', 'stubbfräsning', 'beskärning', 'arborist', 'trädvård']
            if any(keyword in text_content for keyword in arborist_keywords):
                return True
            
            return False
            
        except Exception as e:
            self.logger.debug(f"Error verifying {url}: {e}")
            return False
    
    def search_company_website(self, company_name: str) -> Optional[str]:
        """Search for company website using enhanced URL construction."""
        self.logger.info(f"Searching for website: {company_name}")
        
        # Try constructed URLs with liberal matching
        potential_urls = self.construct_potential_websites(company_name)
        for url in potential_urls:
            if self.verify_website(url, company_name):
                self.logger.info(f"Found constructed website: {url}")
                return url
        
        self.logger.info(f"No website found for {company_name}")
        return None
    
    def generate_google_search_url(self, company_name: str, location: str) -> str:
        """Generate Google search URL for manual research."""
        query = f'{company_name} {location}'
        return f"https://www.google.com/search?q={quote_plus(query)}"
    
    def generate_google_maps_url(self, company_name: str, address: str, location: str) -> str:
        """Generate Google Maps URL for manual address lookup."""
        if address:
            query = f"{company_name} {address} {location}"
        else:
            query = f"{company_name} {location}"
        return f"https://www.google.com/maps/search/{quote_plus(query)}"
    
    def find_contact_pages(self, base_url: str, soup: BeautifulSoup) -> List[str]:
        """Find potential contact page URLs."""
        contact_pages = []
        
        # Look for contact page links
        contact_keywords = ['kontakt', 'contact', 'kontakta', 'om-oss', 'about']
        
        links = soup.find_all('a', href=True)
        for link in links:
            href = link.get('href', '').lower()
            text = link.get_text().lower()
            
            if any(keyword in href or keyword in text for keyword in contact_keywords):
                full_url = urljoin(base_url, link.get('href'))
                if full_url not in contact_pages:
                    contact_pages.append(full_url)
        
        return contact_pages[:3]  # Limit to 3 contact pages
    
    def scrape_company_website(self, url: str) -> Dict[str, any]:
        """Scrape contact information from company website."""
        data = {
            'emails': [],
            'phones': [],
            'description': '',
            'services': {service: False for service in self.service_keywords.keys()}
        }
        
        try:
            self.respect_rate_limit()
            
            response = self.session.get(url, timeout=8)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract text content from main page
            text_content = soup.get_text()
            
            # Extract contact information from main page
            emails = self.extract_emails(text_content)
            phones = self.extract_phone_numbers(text_content)
            
            # Look for contact pages
            contact_pages = self.find_contact_pages(url, soup)
            
            # Scrape contact pages for additional info
            for contact_url in contact_pages:
                try:
                    self.respect_rate_limit(0.5)
                    contact_response = self.session.get(contact_url, timeout=5)
                    if contact_response.status_code == 200:
                        contact_soup = BeautifulSoup(contact_response.content, 'html.parser')
                        contact_text = contact_soup.get_text()
                        
                        emails.extend(self.extract_emails(contact_text))
                        phones.extend(self.extract_phone_numbers(contact_text))
                        text_content += ' ' + contact_text
                        
                        self.logger.debug(f"Scraped contact page: {contact_url}")
                        
                except Exception as e:
                    self.logger.debug(f"Error scraping contact page {contact_url}: {e}")
                    continue
            
            # Remove duplicates and store
            data['emails'] = list(set(emails))
            data['phones'] = list(set(phones))
            
            # Get description from meta tags or first paragraph
            meta_desc = soup.find('meta', attrs={'name': 'description'})
            if meta_desc:
                data['description'] = meta_desc.get('content', '')[:500]
            else:
                # Try to get from first paragraph or header
                for element in soup.find_all(['p', 'h1', 'h2']):
                    text = element.get_text().strip()
                    if len(text) > 50:
                        data['description'] = text[:500]
                        break
            
            # Classify services
            full_text = text_content + ' ' + data['description']
            data['services'] = self.classify_services(full_text)
            
            self.logger.info(f"Scraped {url}: {len(data['emails'])} emails, {len(data['phones'])} phones from {1 + len(contact_pages)} pages")
            
        except Exception as e:
            self.logger.error(f"Error scraping {url}: {e}")
        
        return data
    
    def geocode_company_address(self, company_row: pd.Series) -> Tuple[Optional[float], Optional[float]]:
        """Geocode company address to get latitude and longitude coordinates."""
        company_name = company_row['organisationsnamn_bv_ren']
        address = str(company_row.get('gatuadress', '')).strip()
        postal_code = str(company_row.get('postnummer', '')).strip()
        city = str(company_row.get('postort', '')).strip()
        
        # Skip if insufficient address information
        if not address or not city:
            self.logger.debug(f"Skipping geocoding for {company_name}: insufficient address info")
            return None, None
        
        try:
            self.logger.info(f"Geocoding address for: {company_name}")
            result = self.geocoder.geocode_address(address, postal_code, city)
            
            if result.success:
                self.stats['addresses_geocoded'] += 1
                self.logger.info(f"✅ Geocoded {company_name}: {result.latitude:.6f}, {result.longitude:.6f}")
                return result.latitude, result.longitude
            else:
                self.stats['geocoding_failed'] += 1
                self.logger.warning(f"❌ Geocoding failed for {company_name}: {result.error_message}")
                return None, None
                
        except Exception as e:
            self.stats['geocoding_failed'] += 1
            self.logger.error(f"Error geocoding {company_name}: {e}")
            return None, None
    
    def enhance_company(self, company_row: pd.Series) -> Dict[str, any]:
        """Enhance a single company's data."""
        company_name = company_row['organisationsnamn_bv_ren']
        location = str(company_row['postort'])
        address = str(company_row.get('gatuadress', ''))
        existing_description = str(company_row.get('verksamhetsbeskrivning', ''))
        
        self.logger.info(f"Enhancing: {company_name} in {location}")
        
        enhancement = {
            'website': '',
            'emails': '',
            'phones': '',
            'offers_trädfällning': False,
            'offers_stubbfräsning': False,
            'offers_beskärning': False,
            'offers_häckklippning': False,
            'offers_kostnadsfri_offert': False,
            'google_search_url': '',
            'google_maps_url': '',
            'latitude': None,
            'longitude': None
        }
        
        # Analyze existing description for services
        existing_services = self.classify_services(existing_description)
        for service, found in existing_services.items():
            enhancement[f'offers_{service}'] = found
        
        # Try to find website using enhanced URL construction
        website_data = None
        website = self.search_company_website(company_name)
        if website:
            enhancement['website'] = website
            self.stats['websites_found'] += 1
            
            # Scrape website for contact information
            website_data = self.scrape_company_website(website)
            
            if website_data['emails']:
                enhancement['emails'] = '; '.join(website_data['emails'][:3])
                self.stats['emails_found'] += 1
            
            if website_data['phones']:
                enhancement['phones'] = '; '.join(website_data['phones'][:3])
                self.stats['phones_found'] += 1
            
            # Update services with website data (combine with existing)
            for service, found in website_data['services'].items():
                # Set to True if found in either description OR website
                enhancement[f'offers_{service}'] = enhancement[f'offers_{service}'] or found
        
        # Geocode company address
        latitude, longitude = self.geocode_company_address(company_row)
        if latitude is not None and longitude is not None:
            enhancement['latitude'] = latitude
            enhancement['longitude'] = longitude
        
        # Generate helper URLs for manual research
        enhancement['google_search_url'] = self.generate_google_search_url(company_name, location)
        enhancement['google_maps_url'] = self.generate_google_maps_url(company_name, address, location)
        
        # Count services found
        services_found = sum(1 for key in enhancement.keys() if key.startswith('offers_') and enhancement[key])
        if services_found > 0:
            self.stats['services_classified'] += 1
        
        self.stats['companies_processed'] += 1
        
        return enhancement
    
    def enhance_dataset(self, input_file: str) -> pd.DataFrame:
        """Enhance entire dataset."""
        self.logger.info(f"Loading data from {input_file}")
        
        try:
            df = pd.read_csv(input_file, dtype={'phones': str})
            self.logger.info(f"Loaded {len(df)} companies")
        except Exception as e:
            self.logger.error(f"Error loading file: {e}")
            return pd.DataFrame()
        
        # Add enhancement columns
        enhancement_columns = [
            'website', 'emails', 'phones',
            'offers_trädfällning', 'offers_stubbfräsning', 'offers_beskärning', 'offers_häckklippning', 'offers_kostnadsfri_offert',
            'google_search_url', 'google_maps_url', 'latitude', 'longitude'
        ]
        
        for col in enhancement_columns:
            if col.startswith('offers_'):
                df[col] = False
            elif col in ['latitude', 'longitude']:
                df[col] = None
            else:
                df[col] = ''
        
        # Process each company
        for index, row in df.iterrows():
            try:
                enhancement = self.enhance_company(row)
                
                # Update dataframe
                for key, value in enhancement.items():
                    df.at[index, key] = value
                
                # Progress logging
                if (index + 1) % 5 == 0:
                    self.logger.info(f"Processed {index + 1}/{len(df)} companies")
                
                # Respectful delay between companies
                self.respect_rate_limit(1.0)
                
            except Exception as e:
                self.logger.error(f"Error enhancing company at index {index}: {e}")
                self.stats['failed_searches'] += 1
                continue
        
        return df
    
    def export_enhanced_data(self, df: pd.DataFrame, original_filename: str):
        """Export enhanced data to Cities_enhanced directory."""
        if df.empty:
            self.logger.warning("No data to export")
            return
        
        # Create output directory inside data/processed
        base_dir = Path(__file__).parent.parent
        output_dir = base_dir / "data" / "processed" / "Cities_enhanced"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate output filename
        original_name = Path(original_filename).stem
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"{original_name}_enhanced_{timestamp}.csv"
        
        # Export enhanced data
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"Enhanced data exported to {output_file}")
        
        # Export statistics
        stats_file = output_dir / f"{original_name}_enhancement_stats_{timestamp}.json"
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(self.stats, f, indent=2, ensure_ascii=False)
        self.logger.info(f"Statistics exported to {stats_file}")
        
        # Print summary
        print("\n" + "="*70)
        print("COMPANY DATA ENHANCEMENT COMPLETE")
        print("="*70)
        print(f"Companies processed: {self.stats['companies_processed']}")
        print(f"Websites found: {self.stats['websites_found']}")
        print(f"Emails found: {self.stats['emails_found']}")
        print(f"Phone numbers found: {self.stats['phones_found']}")
        print(f"Addresses geocoded: {self.stats['addresses_geocoded']}")
        print(f"Geocoding failed: {self.stats['geocoding_failed']}")
        print(f"Companies with classified services: {self.stats['services_classified']}")
        print(f"Failed searches: {self.stats['failed_searches']}")
        
        if self.stats['companies_processed'] > 0:
            success_rate = ((self.stats['companies_processed'] - self.stats['failed_searches']) / self.stats['companies_processed']) * 100
            print(f"Success rate: {success_rate:.1f}%")
            
            total_geocoding_attempts = self.stats['addresses_geocoded'] + self.stats['geocoding_failed']
            if total_geocoding_attempts > 0:
                geocoding_success_rate = (self.stats['addresses_geocoded'] / total_geocoding_attempts) * 100
                print(f"Geocoding success rate: {geocoding_success_rate:.1f}%")
        
        print(f"Enhanced data saved to: {output_file}")
        print("="*70)

def process_all_cities():
    """Process all cities from the Cities directory."""
    enhancer = CompanyDataEnhancer()
    
    # Set up paths
    base_dir = Path(__file__).parent.parent
    cities_dir = base_dir / "data" / "processed" / "Cities"
    
    if not cities_dir.exists():
        print(f"Error: Cities directory not found at {cities_dir}")
        return
    
    # Find all CSV files
    csv_files = list(cities_dir.glob("*.csv"))
    if not csv_files:
        print(f"No CSV files found in {cities_dir}")
        return
    
    print(f"Found {len(csv_files)} cities to process")
    
    processed = 0
    failed = 0
    
    for i, csv_file in enumerate(csv_files, 1):
        try:
            print(f"\n{'='*70}")
            print(f"Processing {i}/{len(csv_files)}: {csv_file.name}")
            print(f"{'='*70}")
            
            # Enhance the dataset
            enhanced_df = enhancer.enhance_dataset(str(csv_file))
            
            # Export results
            enhancer.export_enhanced_data(enhanced_df, str(csv_file))
            
            processed += 1
            print(f"✅ Successfully processed {csv_file.name}")
            
        except KeyboardInterrupt:
            print(f"\n❌ Processing interrupted by user at {csv_file.name}")
            break
        except Exception as e:
            print(f"❌ Failed to process {csv_file.name}: {e}")
            failed += 1
            continue
    
    print(f"\n{'='*70}")
    print("BATCH PROCESSING COMPLETE")
    print(f"{'='*70}")
    print(f"Total files: {len(csv_files)}")
    print(f"Successfully processed: {processed}")
    print(f"Failed: {failed}")
    print(f"{'='*70}")

def main():
    """Main function."""
    if len(sys.argv) == 1:
        # No arguments - show usage
        print("Usage:")
        print("  python enhance_company_data.py <input_csv_file>     # Process single city")
        print("  python enhance_company_data.py --all               # Process all cities")
        print("")
        print("Examples:")
        print("  python enhance_company_data.py data/processed/Cities/037_SOLNA_8_companies_20250806_181538.csv")
        print("  python enhance_company_data.py --all")
        sys.exit(1)
    
    if len(sys.argv) == 2 and sys.argv[1] == "--all":
        # Process all cities
        try:
            process_all_cities()
        except KeyboardInterrupt:
            print("\nBatch processing interrupted by user")
        except Exception as e:
            print(f"Batch processing failed: {e}")
        return
    
    if len(sys.argv) != 2:
        print("Error: Invalid number of arguments")
        print("Use --help for usage information")
        sys.exit(1)
    
    # Single file processing
    input_file = sys.argv[1]
    
    if input_file in ['--help', '-h']:
        print("Usage:")
        print("  python enhance_company_data.py <input_csv_file>     # Process single city")
        print("  python enhance_company_data.py --all               # Process all cities")
        print("")
        print("Examples:")
        print("  python enhance_company_data.py data/processed/Cities/037_SOLNA_8_companies_20250806_181538.csv")
        print("  python enhance_company_data.py --all")
        return
    
    if not Path(input_file).exists():
        print(f"Error: File {input_file} not found")
        sys.exit(1)
    
    enhancer = CompanyDataEnhancer()
    
    try:
        # Enhance the dataset
        enhanced_df = enhancer.enhance_dataset(input_file)
        
        # Export results
        enhancer.export_enhanced_data(enhanced_df, input_file)
        
    except KeyboardInterrupt:
        print("\nEnhancement interrupted by user")
    except Exception as e:
        print(f"Enhancement failed: {e}")

if __name__ == "__main__":
    main()