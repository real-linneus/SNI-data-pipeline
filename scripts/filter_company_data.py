#!/usr/bin/env python3
"""
Company Data Filter Script
Filters and combines Swedish company data from SCB and Bolagsverket sources.

Usage: python filter_company_data.py
"""

import pandas as pd
import numpy as np
import json
import re
import logging
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from datetime import datetime
import sys

class CompanyDataProcessor:
    def __init__(self):
        self.setup_logging()
        # Update paths to use data/raw directory relative to project root
        self.base_dir = Path(__file__).parent.parent
        self.scb_file = self.base_dir / "data" / "raw" / "scb_bulkfil_JE_20250721T061126_31.txt"
        self.bolagsverket_file = self.base_dir / "data" / "raw" / "bolagsverket_bulkfil.txt"
        
        # Define relevant juridiska former (legal forms)
        self.relevant_legal_forms = {
            10: "Fysiska personer (enskild näringsidkare)",
            31: "Handelsbolag, kommanditbolag",
            41: "Bankaktiebolag",
            42: "Försäkringsaktiebolag", 
            43: "Europabolag",
            49: "Övriga aktiebolag",
            51: "Ekonomiska föreningar",
            53: "Bostadsrättsföreningar",
            54: "Kooperativa hyresrättsföreningar"
        }
        
        self.stats = {
            'scb_total': 0,
            'bolagsverket_total': 0,
            'scb_filtered': 0,
            'bolagsverket_filtered': 0,
            'matched_companies': 0,
            'final_count': 0
        }
    
    def setup_logging(self):
        """Setup logging configuration."""
        # Create logs directory path
        base_dir = Path(__file__).parent.parent
        log_file = base_dir / "logs" / "company_data_processing.log"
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
    
    def load_scb_data(self) -> pd.DataFrame:
        """Load and filter SCB data."""
        self.logger.info("Loading SCB data...")
        self.logger.info(f"SCB file path: {self.scb_file}")
        self.logger.info(f"SCB file exists: {self.scb_file.exists()}")
        
        try:
            # Read in chunks to handle large file
            chunk_list = []
            chunk_size = 50000
            
            for chunk in pd.read_csv(
                str(self.scb_file),
                sep='\t',
                header=0,
                dtype=str,
                chunksize=chunk_size,
                encoding='latin-1',
                on_bad_lines='skip'
            ):
                chunk_list.append(chunk)
                self.logger.info(f"Loaded chunk with {len(chunk)} rows")
            
            df = pd.concat(chunk_list, ignore_index=True)
            self.stats['scb_total'] = len(df)
            self.logger.info(f"Total SCB records loaded: {len(df)}")
            
            return df
            
        except Exception as e:
            self.logger.error(f"Error loading SCB data: {e}")
            return pd.DataFrame()
    
    def load_bolagsverket_data(self) -> pd.DataFrame:
        """Load and filter Bolagsverket data."""
        self.logger.info("Loading Bolagsverket data...")
        self.logger.info(f"Bolagsverket file path: {self.bolagsverket_file}")
        self.logger.info(f"Bolagsverket file exists: {self.bolagsverket_file.exists()}")
        
        try:
            # Read in chunks
            chunk_list = []
            chunk_size = 50000
            
            for chunk in pd.read_csv(
                str(self.bolagsverket_file),
                sep=';',
                dtype=str,
                chunksize=chunk_size,
                encoding='utf-8',
                on_bad_lines='skip',
                quotechar='"'
            ):
                chunk_list.append(chunk)
                self.logger.info(f"Loaded Bolagsverket chunk with {len(chunk)} rows")
            
            df = pd.concat(chunk_list, ignore_index=True)
            self.stats['bolagsverket_total'] = len(df)
            self.logger.info(f"Total Bolagsverket records loaded: {len(df)}")
            
            return df
            
        except Exception as e:
            self.logger.error(f"Error loading Bolagsverket data: {e}")
            return pd.DataFrame()
    
    def filter_scb_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter SCB data based on business criteria."""
        self.logger.info("Filtering SCB data...")
        
        if df.empty:
            return df
        
        original_count = len(df)
        
        # Convert relevant columns to numeric
        df['FtgStat'] = pd.to_numeric(df['FtgStat'], errors='coerce')
        df['JEStat'] = pd.to_numeric(df['JEStat'], errors='coerce')
        df['JurForm'] = pd.to_numeric(df['JurForm'], errors='coerce')
        
        # Filter active companies
        # FtgStat: 1 = active, 0 = never active, 9 = inactive
        # JEStat: 1 = in population and registered, 2 = in population other registration, 9 = no longer in population
        active_filter = (df['FtgStat'] == 1) & (df['JEStat'].isin([1, 2]))
        df = df[active_filter]
        
        self.logger.info(f"After activity filter: {len(df)} records (removed {original_count - len(df)})")
        
        # Filter relevant legal forms
        legal_form_filter = df['JurForm'].isin(self.relevant_legal_forms.keys())
        df = df[legal_form_filter]
        
        # Clean organization numbers
        df = self.clean_organization_numbers(df, 'PeOrgNr')
        
        # Remove records with invalid organization numbers
        df = df[df['PeOrgNr'].notna() & (df['PeOrgNr'] != '')]
        
        self.stats['scb_filtered'] = len(df)
        self.logger.info(f"SCB data filtered: {len(df)} records remaining")
        
        return df
    
    def filter_bolagsverket_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter Bolagsverket data based on business criteria."""
        self.logger.info("Filtering Bolagsverket data...")
        
        if df.empty:
            return df
        
        original_count = len(df)
        
        # Filter out deregistered companies (those with avregistreringsdatum)
        active_filter = df['avregistreringsdatum'].isna() | (df['avregistreringsdatum'] == '')
        df = df[active_filter]
        
        self.logger.info(f"After deregistration filter: {len(df)} records (removed {original_count - len(df)})")
        
        # Clean organization identifiers
        df = self.clean_organization_numbers(df, 'organisationsidentitet')
        
        # Remove records with invalid organization numbers
        df = df[df['organisationsidentitet'].notna() & (df['organisationsidentitet'] != '')]
        
        self.stats['bolagsverket_filtered'] = len(df)
        self.logger.info(f"Bolagsverket data filtered: {len(df)} records remaining")
        
        return df
    
    def clean_organization_numbers(self, df: pd.DataFrame, col_name: str) -> pd.DataFrame:
        """Clean and standardize organization numbers."""
        if col_name not in df.columns:
            return df
        
        def clean_org_nr(org_nr):
            if pd.isna(org_nr) or org_nr == '':
                return None
            
            # Convert to string and remove special characters
            org_nr = str(org_nr)
            
            # For Bolagsverket data, extract org number from complex format
            if '$ORGNR-IDORG' in org_nr:
                org_nr = org_nr.split('$')[0]
            
            # Remove non-digit characters
            org_nr = re.sub(r'[^\d]', '', org_nr)
            
            # Validate length (should be 10 or 12 digits)
            if len(org_nr) not in [10, 12]:
                return None
                
            return org_nr
        
        df[col_name] = df[col_name].apply(clean_org_nr)
        return df
    
    def merge_datasets(self, scb_df: pd.DataFrame, bolagsverket_df: pd.DataFrame) -> pd.DataFrame:
        """Merge SCB and Bolagsverket datasets on organization number."""
        self.logger.info("Merging datasets...")
        
        if scb_df.empty or bolagsverket_df.empty:
            self.logger.warning("One or both datasets are empty, cannot merge")
            return pd.DataFrame()
        
        # For merging, we need to standardize org numbers
        # SCB PeOrgNr might be 12 digits (16 + 10-digit org nr for companies)
        # Bolagsverket organisationsidentitet should be the base org number
        
        def standardize_for_merge(org_nr):
            if pd.isna(org_nr):
                return None
            org_nr = str(org_nr)
            # If it's 12 digits and starts with 16, take last 10 digits
            if len(org_nr) == 12 and org_nr.startswith('16'):
                return org_nr[2:]
            return org_nr
        
        scb_df['merge_key'] = scb_df['PeOrgNr'].apply(standardize_for_merge)
        bolagsverket_df['merge_key'] = bolagsverket_df['organisationsidentitet'].apply(standardize_for_merge)
        
        # Perform inner join to get companies present in both datasets
        merged_df = pd.merge(
            scb_df,
            bolagsverket_df,
            on='merge_key',
            how='inner',
            suffixes=('_scb', '_bv')
        )
        
        self.stats['matched_companies'] = len(merged_df)
        self.logger.info(f"Merged datasets: {len(merged_df)} matching companies found")
        
        return merged_df
    
    def clean_company_name(self, name):
        """Clean company name by removing Bolagsverket metadata."""
        if pd.isna(name) or name == '':
            return name
        
        name = str(name)
        # Remove $FORETAGSNAMN-ORGNAM$date pattern
        if '$FORETAGSNAMN-ORGNAM$' in name:
            name = name.split('$FORETAGSNAMN-ORGNAM$')[0]
        
        return name.strip()
    
    def create_final_dataset(self, merged_df: pd.DataFrame) -> pd.DataFrame:
        """Create final cleaned dataset with selected columns."""
        self.logger.info("Creating final dataset...")
        
        if merged_df.empty:
            return merged_df
        
        # Select and rename columns for final output
        final_columns = {
            'PeOrgNr': 'organisationsnummer',
            'Namn': 'namn_scb',
            'Foretagsnamn': 'foretagsnamn_scb',
            'organisationsnamn': 'organisationsnamn_bv',
            'JurForm': 'juridisk_form_kod',
            'organisationsform': 'organisationsform_bv',
            'FtgStat': 'foretagsstatus',
            'JEStat': 'je_status',
            'Gatuadress': 'gatuadress',
            'PostNr': 'postnummer',
            'PostOrt': 'postort',
            'postadress': 'postadress_bv',
            'verksamhetsbeskrivning': 'verksamhetsbeskrivning',
            'RegDatKtid': 'registreringsdatum_scb',
            'registreringsdatum': 'registreringsdatum_bv',
            # Add SNI codes
            'Ng1': 'sni_kod_1',
            'Ng2': 'sni_kod_2', 
            'Ng3': 'sni_kod_3',
            'Ng4': 'sni_kod_4',
            'Ng5': 'sni_kod_5'
        }
        
        # Create final dataframe with selected columns
        final_df = pd.DataFrame()
        for old_col, new_col in final_columns.items():
            if old_col in merged_df.columns:
                final_df[new_col] = merged_df[old_col]
        
        # Clean company names from Bolagsverket
        if 'organisationsnamn_bv' in final_df.columns:
            final_df['organisationsnamn_bv_ren'] = final_df['organisationsnamn_bv'].apply(self.clean_company_name)
        
        # Add legal form description
        juridisk_form_map = {str(k): v for k, v in self.relevant_legal_forms.items()}
        final_df['juridisk_form_beskrivning'] = final_df['juridisk_form_kod'].map(juridisk_form_map)
        
        # Remove duplicates based on organization number
        final_df = final_df.drop_duplicates(subset=['organisationsnummer'])
        
        self.stats['final_count'] = len(final_df)
        self.logger.info(f"Final dataset created: {len(final_df)} unique companies")
        
        return final_df
    
    def export_data(self, df: pd.DataFrame, base_name: str = "filtered_companies"):
        """Export data to CSV and JSON formats."""
        self.logger.info("Exporting data...")
        
        if df.empty:
            self.logger.warning("No data to export")
            return
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Create data/processed directory path
        processed_dir = self.base_dir / "data" / "processed"
        processed_dir.mkdir(parents=True, exist_ok=True)
        
        # Export to CSV
        csv_file = processed_dir / f"{base_name}_{timestamp}.csv"
        df.to_csv(csv_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"Data exported to {csv_file}")
        
        # Export to JSON
        json_file = processed_dir / f"{base_name}_{timestamp}.json"
        df.to_json(json_file, orient='records', force_ascii=False, indent=2)
        self.logger.info(f"Data exported to {json_file}")
        
        # Export statistics
        stats_file = processed_dir / f"processing_stats_{timestamp}.json"
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(self.stats, f, indent=2, ensure_ascii=False)
        self.logger.info(f"Statistics exported to {stats_file}")
    
    def run(self):
        """Main processing pipeline."""
        self.logger.info("Starting company data processing pipeline...")
        start_time = datetime.now()
        
        try:
            # Load data
            scb_df = self.load_scb_data()
            bolagsverket_df = self.load_bolagsverket_data()
            
            if scb_df.empty or bolagsverket_df.empty:
                self.logger.error("Failed to load source data")
                return
            
            # Filter data
            scb_filtered = self.filter_scb_data(scb_df)
            bolagsverket_filtered = self.filter_bolagsverket_data(bolagsverket_df)
            
            # Merge datasets
            merged_df = self.merge_datasets(scb_filtered, bolagsverket_filtered)
            
            # Create final dataset
            final_df = self.create_final_dataset(merged_df)
            
            # Export results
            self.export_data(final_df)
            
            # Print summary
            end_time = datetime.now()
            duration = end_time - start_time
            
            print("\n" + "="*60)
            print("PROCESSING COMPLETE")
            print("="*60)
            print(f"Processing time: {duration}")
            print(f"SCB records loaded: {self.stats['scb_total']:,}")
            print(f"Bolagsverket records loaded: {self.stats['bolagsverket_total']:,}")
            print(f"SCB records after filtering: {self.stats['scb_filtered']:,}")
            print(f"Bolagsverket records after filtering: {self.stats['bolagsverket_filtered']:,}")
            print(f"Matched companies: {self.stats['matched_companies']:,}")
            print(f"Final unique companies: {self.stats['final_count']:,}")
            print(f"Data reduction: {((self.stats['scb_total'] + self.stats['bolagsverket_total'] - self.stats['final_count']) / (self.stats['scb_total'] + self.stats['bolagsverket_total']) * 100):.1f}%")
            print("="*60)
            
        except Exception as e:
            self.logger.error(f"Pipeline failed: {e}")
            raise

def main():
    """Main function."""
    processor = CompanyDataProcessor()
    processor.run()

if __name__ == "__main__":
    main()