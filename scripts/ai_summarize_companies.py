#!/usr/bin/env python3
"""
AI Company Summarization Script
Takes enhanced company data and generates AI-powered business summaries using local LLM
through Ollama.

Usage: python ai_summarize_companies.py <input_csv_file>
"""

import pandas as pd
import logging
import json
from pathlib import Path
from datetime import datetime
import sys
import requests
from bs4 import BeautifulSoup
import re
import time
import random
from urllib.parse import urljoin
from local_ai_summarizer import LocalAISummarizer


class CompanyAISummarizer:
    def __init__(self):
        self.setup_logging()
        
        # Initialize AI summarizer
        self.ai_summarizer = LocalAISummarizer()
        
        # Setup HTTP session for website scraping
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
            'summaries_generated': 0,
            'summaries_failed': 0,
            'companies_skipped': 0,
            'websites_scraped': 0,
            'website_scraping_failed': 0,
            'fallback_to_description': 0
        }
    
    def setup_logging(self):
        """Setup logging configuration."""
        # Create logs directory path
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "ai_summarization.log"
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
        time.sleep(delay)
    
    def extract_emails(self, text: str) -> list:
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
    
    def find_contact_pages(self, base_url: str, soup: BeautifulSoup) -> list:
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
    
    def scrape_website_content(self, url: str) -> dict:
        """Scrape content from company website for AI summarization."""
        data = {
            'content': '',
            'emails': [],
            'success': False
        }
        
        try:
            self.respect_rate_limit()
            
            response = self.session.get(url, timeout=8)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style", "nav", "footer", "header"]):
                script.decompose()
            
            # Extract main text content
            text_content = soup.get_text()
            
            # Clean up the text
            lines = (line.strip() for line in text_content.splitlines())
            chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
            text_content = ' '.join(chunk for chunk in chunks if chunk)
            
            # Extract emails from main page
            emails = self.extract_emails(text_content)
            
            # Look for contact pages for additional info
            contact_pages = self.find_contact_pages(url, soup)
            
            # Scrape contact pages for additional content
            for contact_url in contact_pages:
                try:
                    self.respect_rate_limit(0.5)
                    contact_response = self.session.get(contact_url, timeout=5)
                    if contact_response.status_code == 200:
                        contact_soup = BeautifulSoup(contact_response.content, 'html.parser')
                        contact_text = contact_soup.get_text()
                        
                        emails.extend(self.extract_emails(contact_text))
                        text_content += ' ' + contact_text
                        
                        self.logger.debug(f"Scraped contact page: {contact_url}")
                        
                except Exception as e:
                    self.logger.debug(f"Error scraping contact page {contact_url}: {e}")
                    continue
            
            # Store results
            data['content'] = text_content[:15000]  # Limit content length
            data['emails'] = list(set(emails))  # Remove duplicates
            data['success'] = True
            
            self.logger.info(f"Successfully scraped website: {url}")
            
        except Exception as e:
            self.logger.error(f"Error scraping website {url}: {e}")
        
        return data
    
    def should_summarize(self, row: pd.Series) -> bool:
        """Check if a company should be summarized."""
        # Skip if already has a summary
        if pd.notna(row.get('business_summary')) and row.get('business_summary', '').strip():
            return False
        
        # Only summarize if we have meaningful description content
        description = row.get('verksamhetsbeskrivning', '')
        if not description or len(description.strip()) < 20:
            return False
            
        return True
    
    def extract_content_for_summary(self, row: pd.Series) -> tuple:
        """
        Extract content for AI summarization, prioritizing website scraping.
        
        Returns:
            tuple: (content_text, content_source, additional_emails)
        """
        company_name = row['organisationsnamn_bv_ren']
        website_url = row.get('website', '')
        
        # First priority: Scrape website content if URL is provided
        if pd.notna(website_url) and website_url.strip() and website_url.startswith('http'):
            self.logger.info(f"Attempting to scrape website for {company_name}: {website_url}")
            
            scraped_data = self.scrape_website_content(website_url.strip())
            
            if scraped_data['success'] and scraped_data['content'].strip():
                self.stats['websites_scraped'] += 1
                
                # Combine website content with original description for richer context
                content_parts = [scraped_data['content']]
                if pd.notna(row.get('verksamhetsbeskrivning')):
                    content_parts.append(f"Officiell beskrivning: {row['verksamhetsbeskrivning']}")
                
                return (
                    ' '.join(content_parts).strip(),
                    'website + description',
                    scraped_data['emails']
                )
            else:
                self.logger.warning(f"Website scraping failed for {company_name}, falling back to description")
                self.stats['website_scraping_failed'] += 1
        
        # Fallback: Use original business description
        if pd.notna(row.get('verksamhetsbeskrivning')):
            self.stats['fallback_to_description'] += 1
            return (
                row['verksamhetsbeskrivning'],
                'description_only',
                []
            )
        
        # No content available
        return ('', 'no_content', [])
    
    def summarize_company(self, row: pd.Series) -> tuple:
        """
        Generate AI summary for a single company.
        
        Returns:
            tuple: (summary_text, model_used, success, content_source, additional_emails)
        """
        company_name = row['organisationsnamn_bv_ren']
        
        if not self.should_summarize(row):
            self.logger.info(f"Skipping {company_name} - already has summary or insufficient content")
            self.stats['companies_skipped'] += 1
            return row.get('business_summary', ''), row.get('ai_model_used', ''), False, 'skipped', []
        
        content, content_source, additional_emails = self.extract_content_for_summary(row)
        
        if not content:
            self.logger.warning(f"No content available for {company_name}")
            self.stats['companies_skipped'] += 1
            return '', '', False, 'no_content', []
        
        try:
            self.logger.info(f"Generating AI summary for: {company_name} (source: {content_source})")
            
            summary_result = self.ai_summarizer.summarize_business_content(company_name, content)
            
            if summary_result.success and summary_result.summary:
                self.stats['summaries_generated'] += 1
                self.logger.info(f"Successfully generated summary for {company_name} ({summary_result.processing_time:.1f}s, source: {content_source})")
                return summary_result.summary, summary_result.model_used, True, content_source, additional_emails
            else:
                self.stats['summaries_failed'] += 1
                self.logger.error(f"Failed to generate summary for {company_name}: {summary_result.error_message}")
                return '', '', False, content_source, additional_emails
                
        except Exception as e:
            self.stats['summaries_failed'] += 1
            self.logger.error(f"Error generating summary for {company_name}: {e}")
            return '', '', False, content_source, additional_emails
    
    def process_dataset(self, input_file: str) -> pd.DataFrame:
        """Process entire dataset and generate AI summaries."""
        self.logger.info(f"Loading data from {input_file}")
        
        try:
            df = pd.read_csv(input_file, dtype={'phones': str})
            self.logger.info(f"Loaded {len(df)} companies")
        except Exception as e:
            self.logger.error(f"Error loading file: {e}")
            return pd.DataFrame()
        
        # Add AI summary columns if they don't exist
        if 'business_summary' not in df.columns:
            df['business_summary'] = ''
        if 'ai_model_used' not in df.columns:
            df['ai_model_used'] = ''
        if 'content_source' not in df.columns:
            df['content_source'] = ''
        if 'scraped_emails' not in df.columns:
            df['scraped_emails'] = ''
        
        # Check if AI is available
        if not self.ai_summarizer.check_ollama_connection():
            self.logger.error("Ollama connection failed. Please ensure Ollama is running and models are available.")
            return df
        
        # Process each company
        total_companies = len(df)
        for index, row in df.iterrows():
            try:
                self.stats['companies_processed'] += 1
                
                summary, model_used, success, content_source, additional_emails = self.summarize_company(row)
                
                # Update dataframe
                if success:
                    df.at[index, 'business_summary'] = summary
                    df.at[index, 'ai_model_used'] = model_used
                    df.at[index, 'content_source'] = content_source
                    
                    # Update scraped emails if new ones were found
                    if additional_emails:
                        existing_emails = str(df.at[index, 'emails']) if pd.notna(df.at[index, 'emails']) else ''
                        combined_emails = existing_emails.split('; ') if existing_emails else []
                        combined_emails.extend(additional_emails)
                        # Remove duplicates and join
                        unique_emails = list(set([email for email in combined_emails if email]))
                        df.at[index, 'scraped_emails'] = '; '.join(unique_emails[:5])  # Limit to 5 emails
                else:
                    df.at[index, 'content_source'] = content_source
                
                # Progress logging
                if (index + 1) % 3 == 0 or (index + 1) == total_companies:
                    progress = ((index + 1) / total_companies) * 100
                    self.logger.info(f"Progress: {index + 1}/{total_companies} ({progress:.1f}%) - Summaries: {self.stats['summaries_generated']}")
                
            except Exception as e:
                self.logger.error(f"Error processing company at index {index}: {e}")
                continue
        
        return df
    
    def export_summarized_data(self, df: pd.DataFrame, original_filename: str):
        """Export data with AI summaries."""
        if df.empty:
            self.logger.warning("No data to export")
            return
        
        # Create output directory inside data/processed
        base_dir = Path(__file__).parent.parent
        output_dir = base_dir / "data" / "processed" / "Cities_ai_summarized"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate output filename
        original_name = Path(original_filename).stem
        # Remove existing timestamp patterns to avoid double-timestamping
        original_name = original_name.replace('_enhanced', '').split('_20')[0]
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"{original_name}_ai_summarized_{timestamp}.csv"
        
        # Export summarized data
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"AI summarized data exported to {output_file}")
        
        # Export statistics
        stats_file = output_dir / f"{original_name}_ai_summary_stats_{timestamp}.json"
        
        # Add summary statistics
        summary_stats = {
            **self.stats,
            'summary_coverage': f"{(self.stats['summaries_generated'] / max(1, self.stats['companies_processed'])) * 100:.1f}%",
            'total_companies_in_file': len(df),
            'companies_with_summaries': len(df[df['business_summary'].str.len() > 0])
        }
        
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(summary_stats, f, indent=2, ensure_ascii=False)
        self.logger.info(f"Statistics exported to {stats_file}")
        
        # Print summary
        print("\n" + "="*70)
        print("AI COMPANY SUMMARIZATION COMPLETE")
        print("="*70)
        print(f"Companies processed: {self.stats['companies_processed']}")
        print(f"AI summaries generated: {self.stats['summaries_generated']}")
        print(f"Websites scraped successfully: {self.stats['websites_scraped']}")
        print(f"Website scraping failed: {self.stats['website_scraping_failed']}")
        print(f"Fallback to description only: {self.stats['fallback_to_description']}")
        print(f"Summaries failed: {self.stats['summaries_failed']}")
        print(f"Companies skipped: {self.stats['companies_skipped']}")
        
        if self.stats['companies_processed'] > 0:
            success_rate = (self.stats['summaries_generated'] / self.stats['companies_processed']) * 100
            print(f"Success rate: {success_rate:.1f}%")
            
            website_scraping_rate = (self.stats['websites_scraped'] / self.stats['companies_processed']) * 100
            print(f"Website scraping success rate: {website_scraping_rate:.1f}%")
        
        companies_with_summaries = len(df[df['business_summary'].str.len() > 0])
        total_companies = len(df)
        coverage = (companies_with_summaries / total_companies) * 100
        print(f"Summary coverage: {companies_with_summaries}/{total_companies} ({coverage:.1f}%)")
        
        # Show content source breakdown
        if 'content_source' in df.columns:
            source_counts = df['content_source'].value_counts()
            print(f"\nContent sources used:")
            for source, count in source_counts.items():
                print(f"  {source}: {count}")
        
        print(f"\nOutput saved to: {output_file}")
        print("="*70)


def process_all_enhanced_cities():
    """Process all cities from the Cities_enhanced directory."""
    summarizer = CompanyAISummarizer()
    
    # Set up paths
    base_dir = Path(__file__).parent.parent
    enhanced_dir = base_dir / "data" / "processed" / "Cities_enhanced"
    
    if not enhanced_dir.exists():
        print(f"Error: Cities_enhanced directory not found at {enhanced_dir}")
        return
    
    # Find all CSV files (look for both "enhanced" and "analyzed" patterns for compatibility)
    csv_files = list(enhanced_dir.glob("*_enhanced_*.csv")) + list(enhanced_dir.glob("*_analyzed_*.csv"))
    if not csv_files:
        print(f"No enhanced/analyzed CSV files found in {enhanced_dir}")
        return
    
    print(f"Found {len(csv_files)} enhanced cities to process")
    
    # Check AI connection first
    if not summarizer.ai_summarizer.check_ollama_connection():
        print("❌ Error: Ollama connection failed. Please ensure Ollama is running and models are available.")
        return
    
    processed = 0
    failed = 0
    
    for i, csv_file in enumerate(csv_files, 1):
        try:
            print(f"\n{'='*70}")
            print(f"Processing {i}/{len(csv_files)}: {csv_file.name}")
            print(f"{'='*70}")
            
            # Process the dataset
            summarized_df = summarizer.process_dataset(str(csv_file))
            
            if not summarized_df.empty:
                # Export results
                summarizer.export_summarized_data(summarized_df, str(csv_file))
                processed += 1
                print(f"✅ Successfully processed {csv_file.name}")
            else:
                print(f"⚠️ No data processed for {csv_file.name}")
                failed += 1
            
        except KeyboardInterrupt:
            print(f"\n❌ Processing interrupted by user at {csv_file.name}")
            break
        except Exception as e:
            print(f"❌ Failed to process {csv_file.name}: {e}")
            failed += 1
            continue
    
    print(f"\n{'='*70}")
    print("BATCH AI SUMMARIZATION COMPLETE")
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
        print("  python ai_summarize_companies.py <input_csv_file>     # Process single city")
        print("  python ai_summarize_companies.py --all               # Process all enhanced cities")
        print("")
        print("Examples:")
        print("  python ai_summarize_companies.py data/processed/Cities_enhanced/037_SOLNA_8_companies_enhanced_20250806_182214.csv")
        print("  python ai_summarize_companies.py --all")
        print("")
        print("Note: Requires Ollama to be running with a model installed (e.g., mistral:7b)")
        sys.exit(1)
    
    if len(sys.argv) == 2 and sys.argv[1] == "--all":
        # Process all enhanced cities
        try:
            process_all_enhanced_cities()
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
        print("  python ai_summarize_companies.py <input_csv_file>     # Process single city")
        print("  python ai_summarize_companies.py --all               # Process all enhanced cities")
        print("")
        print("Examples:")
        print("  python ai_summarize_companies.py data/processed/Cities_enhanced/037_SOLNA_8_companies_enhanced_20250806_182214.csv")
        print("  python ai_summarize_companies.py --all")
        print("")
        print("Note: Requires Ollama to be running with a model installed (e.g., mistral:7b)")
        return
    
    if not Path(input_file).exists():
        print(f"Error: File {input_file} not found")
        sys.exit(1)
    
    summarizer = CompanyAISummarizer()
    
    try:
        # Process the dataset
        summarized_df = summarizer.process_dataset(input_file)
        
        # Export results
        summarizer.export_summarized_data(summarized_df, input_file)
        
    except KeyboardInterrupt:
        print("\nSummarization interrupted by user")
    except Exception as e:
        print(f"Summarization failed: {e}")


if __name__ == "__main__":
    main()