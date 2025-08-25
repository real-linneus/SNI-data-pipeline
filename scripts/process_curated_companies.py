#!/usr/bin/env python3
"""
Comprehensive Processing Script for Curated Companies
Processes manually curated company data through the complete pipeline:
1. Website analysis (emails, phones, services, multi-city detection)
2. AI summarization of business descriptions
3. Preparation for website consumption

Usage: python process_curated_companies.py --all
"""

import subprocess
import sys
from pathlib import Path
import logging
import time

def setup_logging():
    """Setup logging configuration."""
    base_dir = Path(__file__).parent.parent
    log_file = base_dir / "logs" / "curated_processing.log"
    log_file.parent.mkdir(exist_ok=True)
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)

def run_script(script_name, args, logger):
    """Run a script with given arguments and handle errors."""
    base_dir = Path(__file__).parent.parent
    script_path = base_dir / "scripts" / script_name
    
    if not script_path.exists():
        logger.error(f"Script not found: {script_path}")
        return False
    
    cmd = ["python", str(script_path)] + args
    logger.info(f"Running: {' '.join(cmd)}")
    
    try:
        # Run with the virtual environment
        venv_python = base_dir.parent / "venv" / "bin" / "python"
        if venv_python.exists():
            cmd[0] = str(venv_python)
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        
        if result.returncode == 0:
            logger.info(f"✅ {script_name} completed successfully")
            if result.stdout:
                logger.info(f"Output: {result.stdout[-500:]}")  # Last 500 chars
            return True
        else:
            logger.error(f"❌ {script_name} failed with return code {result.returncode}")
            if result.stderr:
                logger.error(f"Error: {result.stderr}")
            if result.stdout:
                logger.error(f"Output: {result.stdout}")
            return False
            
    except subprocess.TimeoutExpired:
        logger.error(f"❌ {script_name} timed out after 1 hour")
        return False
    except Exception as e:
        logger.error(f"❌ Error running {script_name}: {e}")
        return False

def process_curated_workflow():
    """Run the complete curated company processing workflow."""
    logger = setup_logging()
    
    logger.info("🚀 Starting curated company processing workflow")
    
    # Step 1: Website Analysis (emails, phones, services, multi-city detection)
    logger.info("📊 Step 1: Analyzing websites for contact info and services")
    if not run_script("analyze_company_websites.py", ["--curated"], logger):
        logger.error("Website analysis failed. Stopping workflow.")
        return False
    
    time.sleep(2)  # Brief pause between steps
    
    # Step 2: AI Summarization
    logger.info("🤖 Step 2: Running AI summarization on analyzed data")
    if not run_script("ai_summarize_companies.py", ["--all"], logger):
        logger.error("AI summarization failed. Stopping workflow.")
        return False
    
    time.sleep(2)
    
    # Step 3: Convert to JSON for website
    logger.info("📝 Step 3: Converting to JSON format for website")
    if not run_script("convert_csv_to_json.py", [], logger):
        logger.error("JSON conversion failed. Stopping workflow.")
        return False
    
    logger.info("🎉 Curated company processing workflow completed successfully!")
    
    # Final summary
    base_dir = Path(__file__).parent.parent
    enhanced_dir = base_dir / "data" / "processed" / "Cities_enhanced"
    ai_dir = base_dir / "data" / "processed" / "Cities_ai_summarized"
    
    enhanced_files = len(list(enhanced_dir.glob("*.csv"))) if enhanced_dir.exists() else 0
    ai_files = len(list(ai_dir.glob("*.csv"))) if ai_dir.exists() else 0
    
    logger.info(f"📈 Final Status:")
    logger.info(f"   Enhanced files: {enhanced_files}")
    logger.info(f"   AI summarized files: {ai_files}")
    logger.info(f"   Workflow completed at: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    return True

def main():
    """Main function."""
    if len(sys.argv) != 2 or sys.argv[1] != "--all":
        print("Usage: python process_curated_companies.py --all")
        print("")
        print("This script runs the complete processing workflow for manually curated companies:")
        print("1. Website analysis (contact info, services, multi-city detection)")
        print("2. AI summarization of business descriptions")
        print("3. JSON conversion for website consumption")
        print("")
        print("Prerequisites:")
        print("- Manually curated CSV files in data/processed/Cities_curated/")
        print("- Virtual environment with required dependencies")
        print("- Ollama running with Mistral 7B model (for AI summarization)")
        sys.exit(1)
    
    try:
        success = process_curated_workflow()
        if success:
            print("\n🎉 All processing completed successfully!")
            sys.exit(0)
        else:
            print("\n❌ Processing workflow failed. Check logs for details.")
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\n⚠️ Processing interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n💥 Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()