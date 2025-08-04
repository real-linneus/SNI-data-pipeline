#!/usr/bin/env python3
"""
Enhanced Arborist Services Filter Script
Filters companies to find arborist services (trädfällning, stubbfräsning, etc.) 
using SNI code 81300 and enhanced text-based filtering.
Exports companies grouped by postort, ordered by company count.

Usage: python filter_sni_81300.py
"""

import pandas as pd
import json
import logging
import re
from pathlib import Path
from typing import Optional, List
from datetime import datetime
import sys

class ArboristServicesFilter:
    def __init__(self):
        self.setup_logging()
        self.target_sni = "81300"
        
        # Arborist-specific keywords (case-insensitive)
        self.arborist_keywords = [
            'trädfällning', 'trädfall', 'fällning',
            'stubbfräsning', 'stubb',
            'arborist', 'trädarborist',
            'trädvård', 'trädtjänster',
            'trädbeskärning', 'beskärning',
            # 'trädklättring', 'klätterträd',
            # 'rishantering träd', 'riskträd',
            # 'trädfälling', 'trädservice',
            # 'trädtrim', 'trimning träd'
        ]
        
        # Exclusion keywords for generic landscaping
        self.exclusion_keywords = [
            # 'golfbana', 'golf course',
            # 'fotbollsplan', 'idrottsanläggning',
            # 'park och natur', 'parkförvaltning',
            # 'kommun', 'allmän', 'kommunal',
            # 'fastighetsunderhåll', 'städ',
            # 'gräsklippning', 'lawn',
            # 'blommor', 'flower',
            # 'måleri', 'målare',
            # 'snickeri', 'snickare',
        ]
        
        self.stats = {
            'total_loaded': 0,
            'sni_81300_count': 0,
            'keyword_filtered_count': 0,
            'exclusion_filtered_count': 0,
            'final_count': 0,
            'unique_postorts': 0,
            'companies_by_postort': {}
        }
    
    def setup_logging(self):
        """Setup logging configuration."""
        # Create logs directory path
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "arborist_services_filter.log"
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
    
    def find_latest_filtered_file(self) -> Optional[str]:
        """Find the most recent filtered companies CSV file."""
        base_dir = Path(__file__).parent.parent
        processed_dir = base_dir / "data" / "processed"
        csv_files = list(processed_dir.glob('filtered_companies_*.csv'))
        if not csv_files:
            self.logger.error("No filtered companies CSV files found. Run filter_company_data.py first.")
            return None
        
        # Sort by modification time and get the latest
        latest_file = max(csv_files, key=lambda x: x.stat().st_mtime)
        self.logger.info(f"Using latest filtered file: {latest_file}")
        return str(latest_file)
    
    def load_filtered_data(self) -> pd.DataFrame:
        """Load the filtered companies data."""
        csv_file = self.find_latest_filtered_file()
        if not csv_file:
            return pd.DataFrame()
        
        try:
            df = pd.read_csv(csv_file, dtype=str)
            self.stats['total_loaded'] = len(df)
            self.logger.info(f"Loaded {len(df)} companies from {csv_file}")
            return df
        except Exception as e:
            self.logger.error(f"Error loading filtered data: {e}")
            return pd.DataFrame()
    
    def contains_keywords(self, text: str, keywords: List[str]) -> bool:
        """Check if text contains any of the specified keywords (case-insensitive)."""
        if pd.isna(text) or text == '':
            return False
        
        text_lower = str(text).lower()
        return any(keyword.lower() in text_lower for keyword in keywords)
    
    def filter_by_sni_81300(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter companies to only include SNI code 81300."""
        if df.empty:
            return df
        
        self.logger.info(f"Filtering for SNI code {self.target_sni}...")
        
        # Check all SNI code columns
        sni_columns = [col for col in df.columns if col.startswith('sni_kod_')]
        self.logger.info(f"Found SNI columns: {sni_columns}")
        
        if not sni_columns:
            self.logger.warning("No SNI code columns found in data")
            return pd.DataFrame()
        
        # Create filter condition - check if any SNI column contains 81300
        filter_condition = pd.Series([False] * len(df))
        
        for col in sni_columns:
            if col in df.columns:
                # Check for exact match with target SNI code
                col_match = df[col].astype(str).str.strip() == self.target_sni
                filter_condition = filter_condition | col_match
                
                # Log matches found in this column
                matches_in_col = col_match.sum()
                if matches_in_col > 0:
                    self.logger.info(f"Found {matches_in_col} matches in {col}")
        
        # Apply filter
        filtered_df = df[filter_condition].copy()
        self.stats['sni_81300_count'] = len(filtered_df)
        self.logger.info(f"Companies with SNI code {self.target_sni}: {len(filtered_df)}")
        
        return filtered_df
    
    def filter_by_arborist_keywords(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter companies to only include those with arborist-related keywords."""
        if df.empty:
            return df
        
        self.logger.info("Applying arborist keyword filtering...")
        
        # Text columns to search
        text_columns = [
            'namn_scb',
            'foretagsnamn_scb', 
            'organisationsnamn_bv',
            'verksamhetsbeskrivning'
        ]
        
        # Find available text columns
        available_columns = [col for col in text_columns if col in df.columns]
        self.logger.info(f"Searching in columns: {available_columns}")
        
        if not available_columns:
            self.logger.warning("No text columns found for keyword filtering")
            return df
        
        # Create filter condition - check if any text column contains arborist keywords
        filter_condition = pd.Series([False] * len(df))
        
        for col in available_columns:
            col_matches = df[col].apply(lambda x: self.contains_keywords(x, self.arborist_keywords))
            filter_condition = filter_condition | col_matches
            
            # Log matches found in this column
            matches_in_col = col_matches.sum()
            if matches_in_col > 0:
                self.logger.info(f"Found {matches_in_col} arborist keyword matches in {col}")
        
        # Apply filter
        filtered_df = df[filter_condition].copy()
        self.stats['keyword_filtered_count'] = len(filtered_df)
        self.logger.info(f"Companies after arborist keyword filtering: {len(filtered_df)}")
        
        return filtered_df
    
    def filter_out_generic_landscaping(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove companies that appear to be generic landscaping services."""
        if df.empty:
            return df
        
        self.logger.info("Applying exclusion filtering for generic landscaping...")
        
        # Text columns to search
        text_columns = [
            'namn_scb',
            'foretagsnamn_scb',
            'organisationsnamn_bv', 
            'verksamhetsbeskrivning'
        ]
        
        # Find available text columns
        available_columns = [col for col in text_columns if col in df.columns]
        
        if not available_columns:
            return df
        
        # Create exclusion condition - check if any text column contains exclusion keywords
        exclusion_condition = pd.Series([False] * len(df))
        
        for col in available_columns:
            col_exclusions = df[col].apply(lambda x: self.contains_keywords(x, self.exclusion_keywords))
            exclusion_condition = exclusion_condition | col_exclusions
            
            # Log exclusions found in this column
            exclusions_in_col = col_exclusions.sum()
            if exclusions_in_col > 0:
                self.logger.info(f"Excluding {exclusions_in_col} companies based on {col}")
        
        # Apply exclusion filter (keep companies that DON'T match exclusion keywords)
        filtered_df = df[~exclusion_condition].copy()
        excluded_count = len(df) - len(filtered_df)
        
        self.stats['exclusion_filtered_count'] = len(filtered_df)
        self.logger.info(f"Excluded {excluded_count} generic landscaping companies")
        self.logger.info(f"Companies after exclusion filtering: {len(filtered_df)}")
        
        return filtered_df
    
    def export_data(self, df: pd.DataFrame, base_name: str = "arborist_services"):
        """Export filtered data to CSV and JSON formats with selected columns only."""
        if df.empty:
            self.logger.warning("No arborist service companies found to export")
            return
        
        # Select and order specific columns
        export_columns = [
            'organisationsnamn_bv_ren',
            'gatuadress', 
            'postnummer',
            'postort',
            'verksamhetsbeskrivning'
        ]
        
        # Check which columns are available
        available_columns = [col for col in export_columns if col in df.columns]
        missing_columns = [col for col in export_columns if col not in df.columns]
        
        if missing_columns:
            self.logger.warning(f"Missing columns: {missing_columns}")
        
        if not available_columns:
            self.logger.error("No export columns found in data")
            return
        
        # Create export dataframe with selected columns only
        export_df = df[available_columns].copy()
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Create data/processed directory path
        base_dir = Path(__file__).parent.parent
        processed_dir = base_dir / "data" / "processed"
        processed_dir.mkdir(parents=True, exist_ok=True)
        
        # Export to CSV
        csv_file = processed_dir / f"{base_name}_{timestamp}.csv"
        export_df.to_csv(csv_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"Arborist services companies ({len(available_columns)} columns) exported to {csv_file}")
        
        # Export to JSON
        json_file = processed_dir / f"{base_name}_{timestamp}.json"
        export_df.to_json(json_file, orient='records', force_ascii=False, indent=2)
        self.logger.info(f"Arborist services companies exported to {json_file}")
        
        # Export statistics
        stats_file = processed_dir / f"arborist_services_stats_{timestamp}.json"
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(self.stats, f, indent=2, ensure_ascii=False)
        self.logger.info(f"Statistics exported to {stats_file}")
        
        self.stats['final_count'] = len(df)
    
    def export_by_postorts(self, df: pd.DataFrame):
        """Export companies grouped by postort to separate CSV files in Cities directory, ordered by company count."""
        if df.empty:
            self.logger.warning("No data to export by postorts")
            return
        
        if 'postort' not in df.columns:
            self.logger.warning("No 'postort' column found - cannot export by postorts")
            return
        
        self.logger.info("Exporting companies by postort, ordered by company count...")
        
        # Select and order specific columns for export
        export_columns = [
            'organisationsnamn_bv_ren',
            'gatuadress', 
            'postnummer',
            'postort',
            'verksamhetsbeskrivning'
        ]
        
        # Check which columns are available
        available_columns = [col for col in export_columns if col in df.columns]
        missing_columns = [col for col in export_columns if col not in df.columns]
        
        if missing_columns:
            self.logger.warning(f"Missing export columns: {missing_columns}")
        
        if not available_columns:
            self.logger.error("No export columns found in data")
            return
        
        # Create Cities directory if it doesn't exist
        base_dir = Path(__file__).parent.parent
        cities_dir = base_dir / "data" / "processed" / "Cities"
        cities_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Group by postort and count companies
        postort_counts = df['postort'].value_counts()
        self.stats['unique_postorts'] = len(postort_counts)
        self.stats['companies_by_postort'] = postort_counts.to_dict()
        
        self.logger.info(f"Found companies in {len(postort_counts)} unique postorts")
        
        # Group by postort for exporting
        postort_groups = df.groupby('postort')
        postorts_exported = 0
        
        # Export postorts ordered by company count (most companies first)
        for rank, (postort, count) in enumerate(postort_counts.items(), 1):
            if pd.isna(postort) or postort == '':
                continue
                
            postort_df = postort_groups.get_group(postort)
            
            # Select only the specified columns for export
            export_postort_df = postort_df[available_columns].copy()
            
            # Clean postort name for filename
            clean_postort = re.sub(r'[^\w\s-]', '', str(postort)).strip()
            clean_postort = re.sub(r'[-\s]+', '_', clean_postort)
            
            # Export CSV for this postort with rank-based numerical prefix
            csv_file = cities_dir / f"{rank:03d}_{clean_postort}_{count}_companies_{timestamp}.csv"
            export_postort_df.to_csv(csv_file, index=False, encoding='utf-8-sig')
            
            postorts_exported += 1
            self.logger.info(f"Rank {rank}: Exported {count} companies for {postort} to {csv_file}")
        
        self.logger.info(f"Total postorts exported: {postorts_exported}")
        
        # Show top 10 postorts by company count
        self.logger.info("Top 10 postorts by company count:")
        for rank, (postort, count) in enumerate(postort_counts.head(10).items(), 1):
            self.logger.info(f"  {rank}. {postort}: {count} companies")
    
    def run(self):
        """Main processing pipeline."""
        self.logger.info("Starting enhanced arborist services filter pipeline...")
        start_time = datetime.now()
        
        try:
            # Load filtered company data
            df = self.load_filtered_data()
            if df.empty:
                self.logger.error("No data to process")
                return
            
            # Step 1: Filter by SNI code 81300
            sni_filtered_df = self.filter_by_sni_81300(df)
            
            # Step 2: Apply arborist keyword filtering
            keyword_filtered_df = self.filter_by_arborist_keywords(sni_filtered_df)
            
            # Step 3: Remove generic landscaping companies
            final_df = self.filter_out_generic_landscaping(keyword_filtered_df)
            
            # Export results
            self.export_data(final_df)
            
            # Export by postorts
            self.export_by_postorts(final_df)
            
            # Print summary
            end_time = datetime.now()
            duration = end_time - start_time
            
            print("\n" + "="*70)
            print("ENHANCED ARBORIST SERVICES FILTERING COMPLETE")
            print("="*70)
            print(f"Processing time: {duration}")
            print(f"Total companies loaded: {self.stats['total_loaded']:,}")
            print(f"Companies with SNI 81300: {self.stats['sni_81300_count']:,}")
            print(f"After arborist keyword filtering: {self.stats['keyword_filtered_count']:,}")
            print(f"After exclusion filtering: {self.stats['exclusion_filtered_count']:,}")
            print(f"Final arborist services companies: {self.stats['final_count']:,}")
            print(f"Unique postorts with companies: {self.stats['unique_postorts']:,}")
            
            if self.stats['companies_by_postort']:
                print(f"\nTop postorts with arborist services:")
                sorted_postorts = sorted(self.stats['companies_by_postort'].items(), 
                                       key=lambda x: x[1], reverse=True)
                for postort, count in sorted_postorts[:15]:
                    print(f"  {postort}: {count} companies")
            
            if self.stats['total_loaded'] > 0:
                print(f"\nFiltering stages:")
                print(f"  SNI 81300 filter: {(self.stats['sni_81300_count'] / self.stats['total_loaded'] * 100):.2f}%")
                if self.stats['sni_81300_count'] > 0:
                    print(f"  Arborist keywords: {(self.stats['keyword_filtered_count'] / self.stats['sni_81300_count'] * 100):.2f}%")
                    print(f"  After exclusions: {(self.stats['exclusion_filtered_count'] / self.stats['sni_81300_count'] * 100):.2f}%")
                print(f"  Overall precision: {(self.stats['final_count'] / self.stats['total_loaded'] * 100):.4f}%")
            print("="*70)
            
        except Exception as e:
            self.logger.error(f"Arborist services filtering pipeline failed: {e}")
            raise

def main():
    """Main function."""
    filter_processor = ArboristServicesFilter()
    filter_processor.run()

if __name__ == "__main__":
    main()