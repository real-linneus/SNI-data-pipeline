#!/usr/bin/env python3
"""
Company Website Discovery Script (Stage 1)
Finds potential websites, generates helper URLs, and geocodes addresses for Swedish arborist companies.
This script focuses on discovery - no website scraping is performed.

Usage: python discover_company_websites.py <input_csv_file>
       python discover_company_websites.py --all
"""

import pandas as pd
import logging
import json
import re
from pathlib import Path
from typing import Dict, Optional, Tuple
from datetime import datetime
import sys
from urllib.parse import quote_plus
import random
import time
from geocoder import SwedishGeocoder


class CompanyWebsiteDiscoverer:
    def __init__(self):
        self.setup_logging()
        
        # Initialize geocoder
        self.geocoder = SwedishGeocoder()
        
        # Statistics tracking
        self.stats = {
            'companies_processed': 0,
            'websites_found': 0,
            'addresses_geocoded': 0,
            'geocoding_failed': 0,
            'failed_searches': 0
        }
    
    def setup_logging(self):
        """Setup logging configuration."""
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "website_discovery.log"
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
    
    def construct_potential_websites(self, company_name: str) -> list:
        """Generate potential website URLs based on company name."""
        potential_urls = []
        
        # Clean base name and convert Swedish characters
        clean_name = company_name.lower()
        # Convert Swedish characters to ASCII equivalents
        clean_name = clean_name.replace('å', 'a').replace('ä', 'a').replace('ö', 'o')
        clean_name = re.sub(r'[^\w\s]', '', clean_name)
        clean_name = re.sub(r'\s+', '', clean_name)
        
        # Remove common company suffixes
        base_name = clean_name.replace('ab', '').replace('aktiebolag', '').replace('sweden', '').strip()
        
        variations = [base_name, clean_name]
        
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
        
        # Try combining meaningful words (exclude common business terms)
        if len(original_words) >= 2:
            combined = ''.join([clean_word(word) for word in original_words[:3] 
                              if word not in ['ab', 'sweden', 'aktiebolag']])
            if len(combined) > 3:
                variations.append(combined)
        
        # Try without common words
        filtered_words = [word for word in original_words 
                         if word not in ['ab', 'sweden', 'aktiebolag', 'konsult', 'service']]
        if len(filtered_words) >= 1:
            variations.append(''.join([clean_word(word) for word in filtered_words]))
        
        # Generate URLs for each variation
        for variation in variations:
            if len(variation) > 2:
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
        
        return unique_urls[:20]  # Limit to top 20
    
    def verify_website(self, url: str, company_name: str) -> bool:
        """Verify if a URL is a valid company website by checking if it responds."""
        try:
            self.respect_rate_limit(0.5)
            
            import requests
            headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            }
            
            response = requests.get(url, headers=headers, timeout=5)
            return response.status_code == 200
            
        except Exception as e:
            self.logger.debug(f"Error verifying {url}: {e}")
            return False
    
    def search_company_website(self, company_name: str) -> Optional[str]:
        """Search for company website using URL construction."""
        self.logger.info(f"Searching for website: {company_name}")
        
        # Try constructed URLs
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
    
    def discover_company_data(self, company_row: pd.Series) -> Dict[str, any]:
        """Discover website and generate helper data for a single company."""
        company_name = company_row['organisationsnamn_bv_ren']
        location = str(company_row['postort'])
        address = str(company_row.get('gatuadress', ''))
        
        self.logger.info(f"Discovering data for: {company_name} in {location}")
        
        discovery = {
            'website': '',
            'website_status': 'not_found',  # not_found, found, needs_verification
            'google_search_url': '',
            'google_maps_url': '',
            'latitude': None,
            'longitude': None
        }
        
        # Try to find website
        website = self.search_company_website(company_name)
        if website:
            discovery['website'] = website
            discovery['website_status'] = 'found'
            self.stats['websites_found'] += 1
        
        # Generate helper URLs for manual research
        discovery['google_search_url'] = self.generate_google_search_url(company_name, location)
        discovery['google_maps_url'] = self.generate_google_maps_url(company_name, address, location)
        
        # Geocode company address
        latitude, longitude = self.geocode_company_address(company_row)
        if latitude is not None and longitude is not None:
            discovery['latitude'] = latitude
            discovery['longitude'] = longitude
        
        self.stats['companies_processed'] += 1
        
        return discovery
    
    def discover_dataset(self, input_file: str) -> pd.DataFrame:
        """Discover website data for entire dataset."""
        self.logger.info(f"Loading data from {input_file}")
        
        try:
            df = pd.read_csv(input_file)
            self.logger.info(f"Loaded {len(df)} companies")
        except Exception as e:
            self.logger.error(f"Error loading file: {e}")
            return pd.DataFrame()
        
        # Add discovery columns
        discovery_columns = [
            'website', 'website_status', 'google_search_url', 'google_maps_url', 'latitude', 'longitude'
        ]
        
        for col in discovery_columns:
            if col in ['latitude', 'longitude']:
                df[col] = None
            else:
                df[col] = ''
        
        # Process each company
        total_companies = len(df)
        for index, row in df.iterrows():
            try:
                discovery = self.discover_company_data(row)
                
                # Update dataframe
                for key, value in discovery.items():
                    df.at[index, key] = value
                
                # Progress logging
                if (index + 1) % 5 == 0 or (index + 1) == total_companies:
                    progress = ((index + 1) / total_companies) * 100
                    self.logger.info(f"Progress: {index + 1}/{total_companies} ({progress:.1f}%) - Websites found: {self.stats['websites_found']}")
                
                # Respectful delay between companies
                self.respect_rate_limit(1.0)
                
            except Exception as e:
                self.logger.error(f"Error discovering data for company at index {index}: {e}")
                self.stats['failed_searches'] += 1
                continue
        
        return df
    
    def export_discovered_data(self, df: pd.DataFrame, original_filename: str):
        """Export discovered data to Cities_discovered directory."""
        if df.empty:
            self.logger.warning("No data to export")
            return
        
        # Create output directory
        base_dir = Path(__file__).parent.parent
        output_dir = base_dir / "data" / "processed" / "Cities_discovered"
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate output filename
        original_name = Path(original_filename).stem
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = output_dir / f"{original_name}_discovered_{timestamp}.csv"
        
        # Export discovered data
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"Discovered data exported to {output_file}")
        
        # Export statistics
        stats_file = output_dir / f"{original_name}_discovery_stats_{timestamp}.json"
        
        # Add summary statistics
        summary_stats = {
            **self.stats,
            'discovery_coverage': f"{(self.stats['websites_found'] / max(1, self.stats['companies_processed'])) * 100:.1f}%",
            'total_companies_in_file': len(df),
            'companies_with_websites': len(df[df['website'].str.len() > 0])
        }
        
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(summary_stats, f, indent=2, ensure_ascii=False)
        self.logger.info(f"Statistics exported to {stats_file}")
        
        # Print summary
        print("\n" + "="*70)
        print("COMPANY WEBSITE DISCOVERY COMPLETE")
        print("="*70)
        print(f"Companies processed: {self.stats['companies_processed']}")
        print(f"Websites found: {self.stats['websites_found']}")
        print(f"Addresses geocoded: {self.stats['addresses_geocoded']}")
        print(f"Geocoding failed: {self.stats['geocoding_failed']}")
        print(f"Failed searches: {self.stats['failed_searches']}")
        
        if self.stats['companies_processed'] > 0:
            success_rate = ((self.stats['companies_processed'] - self.stats['failed_searches']) / self.stats['companies_processed']) * 100
            website_discovery_rate = (self.stats['websites_found'] / self.stats['companies_processed']) * 100
            print(f"Success rate: {success_rate:.1f}%")
            print(f"Website discovery rate: {website_discovery_rate:.1f}%")
            
            total_geocoding_attempts = self.stats['addresses_geocoded'] + self.stats['geocoding_failed']
            if total_geocoding_attempts > 0:
                geocoding_success_rate = (self.stats['addresses_geocoded'] / total_geocoding_attempts) * 100
                print(f"Geocoding success rate: {geocoding_success_rate:.1f}%")
        
        companies_with_websites = len(df[df['website'].str.len() > 0])
        total_companies = len(df)
        coverage = (companies_with_websites / total_companies) * 100
        print(f"Website coverage: {companies_with_websites}/{total_companies} ({coverage:.1f}%)")
        
        print(f"\nDiscovered data saved to: {output_file}")
        print("\n🔍 Next steps:")
        print("1. Review and validate the discovered websites in the CSV file")
        print("2. Correct any incorrect websites manually")
        print("3. Add any missing websites you know of")
        print("4. Run the website analysis script on the curated data")
        print("="*70)


def process_all_cities():
    """Process all cities from the Cities directory."""
    discoverer = CompanyWebsiteDiscoverer()
    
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
            
            # Discover data for the dataset
            discovered_df = discoverer.discover_dataset(str(csv_file))
            
            if not discovered_df.empty:
                # Export results
                discoverer.export_discovered_data(discovered_df, str(csv_file))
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
    print("BATCH WEBSITE DISCOVERY COMPLETE")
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
        print("  python discover_company_websites.py <input_csv_file>     # Process single city")
        print("  python discover_company_websites.py --all               # Process all cities")
        print("")
        print("Examples:")
        print("  python discover_company_websites.py data/processed/Cities/037_SOLNA_8_companies_20250806_181538.csv")
        print("  python discover_company_websites.py --all")
        print("")
        print("Note: This script only discovers websites and geocodes addresses.")
        print("      Use analyze_company_websites.py after manual curation for content analysis.")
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
        print("  python discover_company_websites.py <input_csv_file>     # Process single city")
        print("  python discover_company_websites.py --all               # Process all cities")
        print("")
        print("Examples:")
        print("  python discover_company_websites.py data/processed/Cities/037_SOLNA_8_companies_20250806_181538.csv")
        print("  python discover_company_websites.py --all")
        print("")
        print("Note: This script only discovers websites and geocodes addresses.")
        print("      Use analyze_company_websites.py after manual curation for content analysis.")
        return
    
    if not Path(input_file).exists():
        print(f"Error: File {input_file} not found")
        sys.exit(1)
    
    discoverer = CompanyWebsiteDiscoverer()
    
    try:
        # Discover website data
        discovered_df = discoverer.discover_dataset(input_file)
        
        # Export results
        discoverer.export_discovered_data(discovered_df, input_file)
        
    except KeyboardInterrupt:
        print("\nWebsite discovery interrupted by user")
    except Exception as e:
        print(f"Website discovery failed: {e}")


if __name__ == "__main__":
    main()