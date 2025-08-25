#!/usr/bin/env python3
"""
Cross-City Data Merger Script
Merges NEW cross-city files created by analyze_company_websites.py with existing city files
to create consolidated city data with all companies (original + cross-city service providers).

Usage: python merge_cross_city_data.py
       python merge_cross_city_data.py --dry-run    # Preview changes without merging
"""

import pandas as pd
import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Tuple, Set
from datetime import datetime
import sys
from collections import defaultdict

class CrossCityDataMerger:
    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.base_dir = Path(__file__).parent.parent
        self.enhanced_dir = self.base_dir / "data" / "processed" / "Cities_enhanced"
        self.cities_dir = self.base_dir / "data" / "processed" / "Cities"
        self.setup_logging()
        
        # Statistics tracking
        self.stats = {
            'new_files_found': 0,
            'cities_affected': 0,
            'companies_merged': 0,
            'duplicates_avoided': 0,
            'new_city_files_created': 0,
            'existing_files_updated': 0,
            'files_processed': 0
        }
        
        # Track merged data
        self.city_data: Dict[str, List[pd.Series]] = defaultdict(list)
        self.city_company_counts: Dict[str, int] = {}
        self.processed_new_files: List[Path] = []
        
    def setup_logging(self):
        """Setup logging configuration."""
        log_file = self.base_dir / "logs" / "cross_city_merge.log"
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
        
    def extract_city_from_filename(self, filename: str) -> str:
        """Extract city name from NEW_CITYNAME_* filename."""
        # Pattern: NEW_CITYNAME_N_companies_analyzed_timestamp.csv
        if filename.startswith('NEW_'):
            parts = filename.split('_')
            if len(parts) >= 2:
                city = parts[1]
                # Handle multi-word cities (they get truncated in filename)
                return city.upper()
        return ""
    
    def normalize_city_name(self, city: str) -> str:
        """Normalize city name for consistent matching."""
        return city.upper().strip().replace('Å', 'A').replace('Ä', 'A').replace('Ö', 'O')
    
    def get_all_city_variants(self, city_name: str) -> List[str]:
        """Get all possible variants of a city name for comprehensive matching."""
        city_upper = city_name.upper().strip()
        city_normalized = self.normalize_city_name(city_name)
        
        variants = [city_upper]
        
        # Add normalized version if different
        if city_normalized != city_upper:
            variants.append(city_normalized)
            
        # Add common Swedish character variations
        variations = {
            'Å': ['A', 'AA'], 'A': ['Å'],
            'Ä': ['A', 'AE'], 'A': ['Ä'], 
            'Ö': ['O', 'OE'], 'O': ['Ö']
        }
        
        additional_variants = set()
        for variant in variants:
            for old_char, new_chars in variations.items():
                if old_char in variant:
                    for new_char in new_chars:
                        additional_variants.add(variant.replace(old_char, new_char))
        
        variants.extend(additional_variants)
        return list(set(variants))  # Remove duplicates
    
    def find_files_by_city_variants(self, directory: Path, city_name: str, pattern_suffix: str) -> List[Path]:
        """Find files using all possible city name variants."""
        all_files = []
        variants = self.get_all_city_variants(city_name)
        
        for variant in variants:
            files = list(directory.glob(f"*_{variant}_*{pattern_suffix}"))
            all_files.extend(files)
            
        # Remove duplicates and return
        return list(set(all_files))
    
    def find_existing_city_file(self, city_name: str) -> Tuple[Path, str]:
        """Find existing analyzed file for a city using enhanced matching, or determine where to create one."""
        self.logger.debug(f"Looking for existing city file for: {city_name}")
        
        # First check Cities_enhanced for analyzed files
        analyzed_files = self.find_files_by_city_variants(self.enhanced_dir, city_name, "_analyzed_*.csv")
        
        if analyzed_files:
            # Return the most recent analyzed file
            latest_file = max(analyzed_files, key=lambda f: f.stat().st_mtime)
            self.logger.info(f"Found existing analyzed file for {city_name}: {latest_file.name}")
            return latest_file, "enhanced"
        
        # Check original Cities directory for basic files
        city_files = self.find_files_by_city_variants(self.cities_dir, city_name, "_companies_*.csv")
            
        if city_files:
            # Return the most recent city file
            latest_file = max(city_files, key=lambda f: f.stat().st_mtime)
            self.logger.info(f"Found existing basic file for {city_name}: {latest_file.name}")
            return latest_file, "basic"
        
        # No existing file found - will need to create new one
        self.logger.debug(f"No existing file found for {city_name} - will create new")
        return None, "new"
    
    def collect_new_files(self) -> List[Path]:
        """Collect all NEW_* files that need to be merged."""
        new_files = list(self.enhanced_dir.glob("NEW_*_analyzed_*.csv"))
        self.stats['new_files_found'] = len(new_files)
        self.logger.info(f"Found {len(new_files)} NEW cross-city files to merge")
        return new_files
    
    def process_new_files(self, new_files: List[Path]):
        """Process all NEW files and group companies by city."""
        for new_file in new_files:
            try:
                city_name = self.extract_city_from_filename(new_file.name)
                if not city_name:
                    self.logger.warning(f"Could not extract city name from {new_file.name}")
                    continue
                
                # Read the NEW file with phones as strings to prevent .0 suffix
                df = pd.read_csv(new_file, encoding='utf-8-sig', dtype={'phones': str})
                
                self.logger.info(f"Processing {new_file.name}: {len(df)} companies for {city_name}")
                
                # Add each company to the city data collection
                for _, row in df.iterrows():
                    self.city_data[city_name].append(row)
                    self.stats['companies_merged'] += 1
                
                self.processed_new_files.append(new_file)
                self.stats['files_processed'] += 1
                
            except Exception as e:
                self.logger.error(f"Error processing {new_file.name}: {e}")
                continue
        
        self.stats['cities_affected'] = len(self.city_data)
        self.logger.info(f"Collected companies for {len(self.city_data)} cities")
    
    def merge_city_data(self, city_name: str, new_companies: List[pd.Series]) -> pd.DataFrame:
        """Merge new companies with existing city data."""
        existing_file, file_type = self.find_existing_city_file(city_name)
        existing_df = pd.DataFrame()
        
        if existing_file and existing_file.exists():
            try:
                existing_df = pd.read_csv(existing_file, encoding='utf-8-sig', dtype={'phones': str})
                self.logger.info(f"Found existing {file_type} file for {city_name}: {existing_file.name} ({len(existing_df)} companies)")
            except Exception as e:
                self.logger.error(f"Error reading existing file {existing_file}: {e}")
                existing_df = pd.DataFrame()
        else:
            self.logger.info(f"No existing file found for {city_name}, will create new file")
        
        # Create DataFrame from new companies
        new_df = pd.DataFrame(new_companies)
        
        # Ensure phones column is string type to prevent .0 suffix
        if 'phones' in new_df.columns:
            new_df['phones'] = new_df['phones'].astype('str').replace('nan', '')
        
        if not existing_df.empty:
            # Check for duplicates based on company name
            company_name_col = 'organisationsnamn_bv_ren'
            if company_name_col in existing_df.columns and company_name_col in new_df.columns:
                existing_names = set(existing_df[company_name_col].astype(str).str.upper())
                
                # Filter out companies that already exist
                original_count = len(new_df)
                new_df = new_df[~new_df[company_name_col].astype(str).str.upper().isin(existing_names)]
                duplicates_removed = original_count - len(new_df)
                
                if duplicates_removed > 0:
                    self.stats['duplicates_avoided'] += duplicates_removed
                    self.logger.info(f"Removed {duplicates_removed} duplicate companies for {city_name}")
        
        # Combine dataframes
        if not existing_df.empty and not new_df.empty:
            # Ensure columns match and phones stay as strings
            combined_df = pd.concat([existing_df, new_df], ignore_index=True, sort=False)
            # Double-check phones are strings after concat
            if 'phones' in combined_df.columns:
                combined_df['phones'] = combined_df['phones'].astype('str').replace('nan', '')
            self.stats['existing_files_updated'] += 1
        elif not new_df.empty:
            combined_df = new_df
            self.stats['new_city_files_created'] += 1
        else:
            combined_df = existing_df
            self.logger.info(f"No new companies to add for {city_name} (all were duplicates)")
            return existing_df
        
        # Update company count
        self.city_company_counts[city_name] = len(combined_df)
        
        self.logger.info(f"Merged data for {city_name}: {len(combined_df)} total companies")
        return combined_df
    
    def generate_output_filename(self, city_name: str, company_count: int) -> str:
        """Generate appropriate filename for merged city data."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Try to extract city code from existing files
        existing_file, _ = self.find_existing_city_file(city_name)
        city_code = "NEW"
        
        if existing_file:
            # Extract city code from existing filename (format: 001_CITYNAME_*)
            filename_parts = existing_file.name.split('_')
            if len(filename_parts) >= 1 and filename_parts[0].isdigit():
                city_code = filename_parts[0]
        
        return f"{city_code}_{city_name}_{company_count}_companies_merged_{timestamp}.csv"
    
    def save_merged_data(self):
        """Save all merged city data to files."""
        for city_name, new_companies in self.city_data.items():
            try:
                # Merge with existing data
                merged_df = self.merge_city_data(city_name, new_companies)
                
                if merged_df.empty:
                    continue
                
                # Generate output filename
                output_filename = self.generate_output_filename(city_name, len(merged_df))
                output_path = self.enhanced_dir / output_filename
                
                if self.dry_run:
                    self.logger.info(f"DRY RUN: Would save {len(merged_df)} companies to {output_filename}")
                else:
                    # Ensure phone numbers are stored as strings to prevent .0 suffix
                    if 'phones' in merged_df.columns:
                        merged_df['phones'] = merged_df['phones'].astype('str').replace('nan', '')
                    
                    # Save merged data
                    merged_df.to_csv(output_path, index=False, encoding='utf-8-sig')
                    self.logger.info(f"✅ Saved merged data: {output_filename}")
                
            except Exception as e:
                self.logger.error(f"Error saving merged data for {city_name}: {e}")
                continue
    
    def cleanup_new_files(self):
        """Archive or remove processed NEW files."""
        if not self.processed_new_files or self.dry_run:
            return
        
        # Create archive directory
        archive_dir = self.enhanced_dir / "archived_new_files"
        archive_dir.mkdir(exist_ok=True)
        
        moved_count = 0
        for new_file in self.processed_new_files:
            try:
                archive_path = archive_dir / new_file.name
                new_file.rename(archive_path)
                moved_count += 1
                self.logger.debug(f"Archived: {new_file.name}")
            except Exception as e:
                self.logger.error(f"Error archiving {new_file.name}: {e}")
        
        self.logger.info(f"Archived {moved_count} processed NEW files to {archive_dir}")
    
    def export_merge_report(self):
        """Export detailed merge report."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_file = self.enhanced_dir / f"cross_city_merge_report_{timestamp}.json"
        
        # Prepare detailed report
        report = {
            'merge_timestamp': timestamp,
            'dry_run': self.dry_run,
            'statistics': self.stats,
            'cities_processed': {
                city: {
                    'companies_added': len(companies),
                    'final_count': self.city_company_counts.get(city, 0)
                }
                for city, companies in self.city_data.items()
            },
            'processed_files': [f.name for f in self.processed_new_files]
        }
        
        if not self.dry_run:
            with open(report_file, 'w', encoding='utf-8') as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
            self.logger.info(f"Merge report saved: {report_file}")
        
        return report
    
    def run_merge(self):
        """Execute the complete merge process."""
        self.logger.info("Starting cross-city data merge process")
        
        if self.dry_run:
            self.logger.info("🔍 DRY RUN MODE - No files will be modified")
        
        # Step 1: Collect NEW files
        new_files = self.collect_new_files()
        if not new_files:
            self.logger.info("No NEW files found to merge")
            return
        
        # Step 2: Process NEW files and group by city
        self.process_new_files(new_files)
        
        # Step 3: Merge and save data
        self.save_merged_data()
        
        # Step 4: Generate report
        report = self.export_merge_report()
        
        # Step 5: Cleanup (only if not dry run)
        if not self.dry_run:
            self.cleanup_new_files()
        
        # Print summary
        self.print_summary(report)
    
    def print_summary(self, report: dict):
        """Print merge summary."""
        print("\n" + "="*70)
        print("CROSS-CITY DATA MERGE COMPLETE" + (" (DRY RUN)" if self.dry_run else ""))
        print("="*70)
        print(f"NEW files processed: {self.stats['files_processed']}")
        print(f"Cities affected: {self.stats['cities_affected']}")
        print(f"Companies merged: {self.stats['companies_merged']}")
        print(f"Duplicates avoided: {self.stats['duplicates_avoided']}")
        print(f"New city files created: {self.stats['new_city_files_created']}")
        print(f"Existing files updated: {self.stats['existing_files_updated']}")
        
        if self.stats['cities_affected'] > 0:
            print(f"\nTop cities by added companies:")
            cities_by_count = sorted(
                [(city, len(companies)) for city, companies in self.city_data.items()],
                key=lambda x: x[1],
                reverse=True
            )
            for city, count in cities_by_count[:10]:
                final_count = self.city_company_counts.get(city, count)
                print(f"  {city}: +{count} companies (total: {final_count})")
        
        print("="*70)


def main():
    """Main function."""
    dry_run = False
    
    if len(sys.argv) > 1:
        if sys.argv[1] in ['--dry-run', '-n']:
            dry_run = True
        elif sys.argv[1] in ['--help', '-h']:
            print("Usage:")
            print("  python merge_cross_city_data.py           # Merge NEW files with existing city data")
            print("  python merge_cross_city_data.py --dry-run # Preview merge without making changes")
            print("")
            print("This script merges NEW cross-city files created by analyze_company_websites.py")
            print("with existing city files to create consolidated city data.")
            return
    
    try:
        merger = CrossCityDataMerger(dry_run=dry_run)
        merger.run_merge()
        
    except KeyboardInterrupt:
        print("\nMerge process interrupted by user")
    except Exception as e:
        print(f"Merge process failed: {e}")
        raise


if __name__ == "__main__":
    main()