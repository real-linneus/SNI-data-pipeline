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
    
    def clean_text_encoding(self, df: pd.DataFrame) -> pd.DataFrame:
        """Fix Swedish character encoding by using context-aware replacement."""
        for col in df.select_dtypes(include=['object']).columns:
            if df[col].dtype == 'object':
                def fix_swedish_chars(text):
                    if pd.isna(text) or text == '':
                        return text
                    
                    text = str(text)
                    
                    # Context-aware Swedish character restoration
                    # Based on the specific patterns seen in your data
                    import re
                    
                    # Pattern 1: "ï¿½lands" -> "Ölands" 
                    text = re.sub(r'ï¿½lands\b', 'Ölands', text)
                    
                    # Pattern 2: "Skï¿½ne" -> "Skåne"
                    text = re.sub(r'Skï¿½ne\b', 'Skåne', text)
                    
                    # Pattern 3: "Fï¿½rsï¿½kring" -> "Försäkring"
                    text = re.sub(r'Fï¿½rsï¿½kring\b', 'Försäkring', text)
                    
                    # General patterns for common Swedish words
                    common_patterns = [
                        # Å patterns
                        (r'ï¿½berg\b', 'Åberg'),
                        (r'ï¿½man\b', 'Åman'),
                        (r'ï¿½strand\b', 'Åstrand'),
                        (r'ï¿½sa\b', 'Åsa'),
                        (r'ï¿½re\b', 'Åre'),
                        (r'Mï¿½lndal\b', 'Mölndal'),
                        (r'Gï¿½teborg\b', 'Göteborg'),
                        
                        # Ä patterns  
                        (r'ï¿½ngelholm\b', 'Ängelholm'),
                        (r'Vï¿½sterï¿½s\b', 'Västerås'),
                        (r'Hï¿½ssleholm\b', 'Hässleholm'),
                        (r'Jï¿½nkï¿½ping\b', 'Jönköping'),
                        
                        # Ö patterns
                        (r'Kï¿½ping\b', 'Köping'),
                        (r'Malmï¿½\b', 'Malmö'),
                        (r'Bï¿½rï¿½s\b', 'Borås'),
                        (r'Nï¿½rrland\b', 'Norrland'),
                        (r'Sï¿½dertï¿½lje\b', 'Södertälje'),
                        
                        # Business-related terms
                        (r'trï¿½dvï¿½rd\b', 'trädvård'),
                        (r'trï¿½dfï¿½llning\b', 'trädfällning'),
                        (r'fï¿½rsï¿½kring\b', 'försäkring'),
                        (r'mï¿½leri\b', 'måleri'),
                        (r'rï¿½dgivning\b', 'rådgivning'),
                        (r'byggnads', 'byggnads'),
                        
                        # Generic replacements for remaining cases
                        # Try to be smart about context
                        (r'ï¿½([bcdfghjklmnpqrstvwxz])', r'å\1'),  # Before consonants, likely å
                        (r'([bcdfghjklmnpqrstvwxz])ï¿½([bcdfghjklmnpqrstvwxz])', r'\1ä\2'),  # Between consonants, likely ä  
                        (r'([bcdfghjklmnpqrstvwxz])ï¿½([aeiou])', r'\1ö\2'),  # Before vowels, likely ö
                    ]
                    
                    # Apply all patterns
                    for pattern, replacement in common_patterns:
                        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
                    
                    # Final cleanup: remove any remaining replacement characters
                    text = text.replace('ï¿½', '')
                    
                    return text
                
                # Apply the fix
                df[col] = df[col].apply(fix_swedish_chars)
                self.logger.info(f"Applied Swedish character restoration to column: {col}")
        
        return df
    
    def load_scb_data(self) -> pd.DataFrame:
        """Load and filter SCB data."""
        self.logger.info("Loading SCB data...")
        self.logger.info(f"SCB file path: {self.scb_file}")
        self.logger.info(f"SCB file exists: {self.scb_file.exists()}")
        
        try:
            # Read in chunks to handle large file
            chunk_list = []
            chunk_size = 50000
            
            # Try different encodings to find the best one for Swedish characters
            encodings_to_try = ['cp1252', 'iso-8859-1', 'latin-1', 'utf-8']
            successful_encoding = None
            
            for encoding in encodings_to_try:
                try:
                    # Test the encoding with a small sample
                    test_chunk = pd.read_csv(
                        str(self.scb_file),
                        sep='\t',
                        header=0,
                        dtype=str,
                        nrows=100,
                        encoding=encoding,
                        on_bad_lines='skip'
                    )
                    
                    # Check if Swedish characters look correct
                    sample_text = ' '.join(test_chunk.select_dtypes(include=['object']).values.flatten()[:50])
                    if 'Ã¥' not in sample_text and 'Ã¤' not in sample_text and 'Ã¶' not in sample_text:
                        successful_encoding = encoding
                        self.logger.info(f"Using encoding: {encoding} for SCB data")
                        break
                        
                except Exception as e:
                    self.logger.debug(f"Encoding {encoding} failed: {e}")
                    continue
            
            if not successful_encoding:
                successful_encoding = 'latin-1'  # Fallback
                self.logger.warning(f"No optimal encoding found, using fallback: {successful_encoding}")
            
            for chunk in pd.read_csv(
                str(self.scb_file),
                sep='\t',
                header=0,
                dtype=str,
                chunksize=chunk_size,
                encoding=successful_encoding,
                on_bad_lines='skip'
            ):
                # DISABLE slow character restoration - we'll use Bolagsverket for corrections
                # chunk = self.clean_text_encoding(chunk)
                
                # Ensure all text columns are properly decoded to UTF-8
                for col in chunk.select_dtypes(include=['object']).columns:
                    chunk[col] = chunk[col].astype(str)
                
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
                # DISABLE slow character restoration - we'll use Bolagsverket for corrections
                # chunk = self.clean_text_encoding(chunk)
                
                # Ensure all text columns are properly handled
                for col in chunk.select_dtypes(include=['object']).columns:
                    chunk[col] = chunk[col].astype(str)
                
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
        
        # Debug: Check column names and sample data
        self.logger.info(f"Bolagsverket columns: {list(df.columns)}")
        self.logger.info(f"Sample of first few rows:\n{df.head(3)}")
        
        # Check if avregistreringsdatum column exists
        if 'avregistreringsdatum' not in df.columns:
            self.logger.error("Column 'avregistreringsdatum' not found in Bolagsverket data!")
            # List similar column names
            similar_cols = [col for col in df.columns if 'avregistrering' in col.lower() or 'datum' in col.lower()]
            self.logger.info(f"Similar columns found: {similar_cols}")
            return df  # Return all data if column not found
        
        # Check avregistreringsdatum values to understand the data
        unique_values = df['avregistreringsdatum'].value_counts().head(10)
        self.logger.info(f"Top avregistreringsdatum values:\n{unique_values}")
        
        # Check for null/empty values
        null_count = df['avregistreringsdatum'].isna().sum()
        empty_count = (df['avregistreringsdatum'] == '').sum()
        self.logger.info(f"Null avregistreringsdatum: {null_count}, Empty: {empty_count}")
        
        # Filter out deregistered companies (those with actual deregistration dates)
        # Keep companies where avregistreringsdatum is null, empty, or contains placeholder values
        active_filter = (
            df['avregistreringsdatum'].isna() | 
            (df['avregistreringsdatum'] == '') |
            (df['avregistreringsdatum'].str.contains('$', na=False)) |  # Placeholder values
            (df['avregistreringsdatum'] == '0')
        )
        df = df[active_filter]
        
        self.logger.info(f"After deregistration filter: {len(df)} records (removed {original_count - len(df)})")
        
        # Check if organisationsidentitet column exists
        if 'organisationsidentitet' not in df.columns:
            self.logger.error("Column 'organisationsidentitet' not found in Bolagsverket data!")
            # List similar column names
            similar_cols = [col for col in df.columns if 'organisation' in col.lower() or 'identitet' in col.lower()]
            self.logger.info(f"Similar columns found: {similar_cols}")
            return df  # Return all data if column not found
        
        # Clean organization identifiers
        df = self.clean_organization_numbers(df, 'organisationsidentitet')
        
        # Remove records with invalid organization numbers
        before_org_filter = len(df)
        df = df[df['organisationsidentitet'].notna() & (df['organisationsidentitet'] != '')]
        self.logger.info(f"After organization number filter: {len(df)} records (removed {before_org_filter - len(df)})")
        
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
        
        # Create lookup dictionaries from Bolagsverket for fixing SCB data
        self.logger.info("Creating correction dictionaries from Bolagsverket data...")
        name_corrections = {}
        address_corrections = {}
        city_corrections = {}
        
        # Build lookup from clean Bolagsverket data
        for _, row in bolagsverket_df.iterrows():
            org_key = row['merge_key']
            if pd.notna(org_key):
                # Name corrections
                if pd.notna(row['organisationsnamn']):
                    clean_name = self.clean_company_name(row['organisationsnamn'])
                    if clean_name and len(clean_name.strip()) > 2:
                        name_corrections[org_key] = clean_name
                
                # Address corrections from postadress
                if pd.notna(row['postadress']):
                    postadress = str(row['postadress'])
                    # Parse Bolagsverket address format: "Street$Person$CITY$PostalCode$Country"
                    # Example: "Björnhuvudvägen 50$Ninna Robéus$ÅKERSBERGA$18493$SE-LAND"
                    parts = postadress.split('$')
                    if len(parts) >= 3:
                        street_part = parts[0].strip()
                        # Skip person name (parts[1]) and get city from parts[2]
                        city = parts[2].strip()
                        
                        # Store city if meaningful
                        if city and len(city) > 1:
                            city_corrections[org_key] = city
                        
                        # Store street if meaningful
                        if street_part and len(street_part.strip()) > 2 and not street_part.startswith('Box'):
                            address_corrections[org_key] = street_part
        
        self.logger.info(f"Built correction dictionaries: {len(name_corrections)} names, {len(address_corrections)} addresses, {len(city_corrections)} cities")
        
        # Fix SCB data using Bolagsverket corrections
        def fix_scb_name_with_bolagsverket(row):
            org_key = row['merge_key']
            scb_name = row.get('Namn', '') or row.get('Foretagsnamn', '')
            
            if org_key in name_corrections and pd.notna(scb_name) and 'ï¿½' in str(scb_name):
                corrected_name = name_corrections[org_key]
                self.logger.debug(f"Corrected name '{scb_name}' → '{corrected_name}'")
                return corrected_name
            
            return scb_name
        
        def fix_scb_address_with_bolagsverket(row):
            org_key = row['merge_key']
            scb_address = row.get('Gatuadress', '')
            
            if org_key in address_corrections and pd.notna(scb_address) and 'ï¿½' in str(scb_address):
                corrected_address = address_corrections[org_key]
                self.logger.debug(f"Corrected address '{scb_address}' → '{corrected_address}'")
                return corrected_address
            
            return scb_address
        
        def fix_scb_city_with_bolagsverket(row):
            org_key = row['merge_key']
            scb_city = row.get('PostOrt', '')
            
            if org_key in city_corrections and pd.notna(scb_city) and 'ï¿½' in str(scb_city):
                corrected_city = city_corrections[org_key]
                self.logger.debug(f"Corrected city '{scb_city}' → '{corrected_city}'")
                return corrected_city
            
            return scb_city
        
        # Apply corrections to SCB data
        if 'Namn' in scb_df.columns:
            scb_df['Namn_corrected'] = scb_df.apply(fix_scb_name_with_bolagsverket, axis=1)
        if 'Foretagsnamn' in scb_df.columns:
            scb_df['Foretagsnamn_corrected'] = scb_df.apply(fix_scb_name_with_bolagsverket, axis=1)
        if 'Gatuadress' in scb_df.columns:
            scb_df['Gatuadress_corrected'] = scb_df.apply(fix_scb_address_with_bolagsverket, axis=1)
        if 'PostOrt' in scb_df.columns:
            scb_df['PostOrt_corrected'] = scb_df.apply(fix_scb_city_with_bolagsverket, axis=1)
        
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
            'Namn_corrected': 'namn_scb',  # Use corrected name if available
            'Foretagsnamn_corrected': 'foretagsnamn_scb',  # Use corrected name if available
            'organisationsnamn': 'organisationsnamn_bv',
            'JurForm': 'juridisk_form_kod',
            'organisationsform': 'organisationsform_bv',
            'FtgStat': 'foretagsstatus',
            'JEStat': 'je_status',
            'Gatuadress_corrected': 'gatuadress',  # Use corrected address if available
            'PostNr': 'postnummer',
            'PostOrt_corrected': 'postort',  # Use corrected city if available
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
            elif old_col == 'Namn_corrected' and 'Namn' in merged_df.columns:
                # Fallback to original column if corrected doesn't exist
                final_df[new_col] = merged_df['Namn']
            elif old_col == 'Foretagsnamn_corrected' and 'Foretagsnamn' in merged_df.columns:
                # Fallback to original column if corrected doesn't exist
                final_df[new_col] = merged_df['Foretagsnamn']
            elif old_col == 'Gatuadress_corrected' and 'Gatuadress' in merged_df.columns:
                # Fallback to original column if corrected doesn't exist
                final_df[new_col] = merged_df['Gatuadress']
            elif old_col == 'PostOrt_corrected' and 'PostOrt' in merged_df.columns:
                # Fallback to original column if corrected doesn't exist
                final_df[new_col] = merged_df['PostOrt']
        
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
        
        # DISABLE slow character restoration - using Bolagsverket corrections instead
        # df_clean = self.clean_text_encoding(df.copy())
        df_clean = df.copy()
        
        # Export to CSV with UTF-8 BOM for Excel compatibility
        csv_file = processed_dir / f"{base_name}_{timestamp}.csv"
        df_clean.to_csv(csv_file, index=False, encoding='utf-8-sig')
        self.logger.info(f"Data exported to {csv_file}")
        
        # Export to JSON with proper UTF-8 encoding
        json_file = processed_dir / f"{base_name}_{timestamp}.json"
        df_clean.to_json(json_file, orient='records', force_ascii=False, indent=2)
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