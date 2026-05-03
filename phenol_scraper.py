import requests
from bs4 import BeautifulSoup
import csv
import logging
from typing import List, Dict, Optional
import time
from urllib.parse import urljoin, urlparse, parse_qs

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class PhenolTableScraper:
    """Scraper for Phenol Explorer retention factors table"""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        self.base_url = "http://phenol-explorer.eu"
        self.table_url = "http://phenol-explorer.eu/retention-factors/polyphenols"
        self.all_data = []
    
    def scrape_all_pages(self) -> List[Dict]:
        """Scrape all pages of the retention factors table"""
        page = 0
        
        while True:
            url = self.table_url if page == 0 else f"{self.table_url}?page={page}"
            logger.info(f"Scraping page {page}: {url}")
            
            try:
                response = self.session.get(url, timeout=10)
                response.raise_for_status()
                
                soup = BeautifulSoup(response.content, 'html.parser')
                rows = self._extract_table_rows(soup)
                
                if not rows:
                    logger.info(f"No more data found on page {page}. Stopping.")
                    break
                
                self.all_data.extend(rows)
                logger.info(f"Extracted {len(rows)} rows from page {page}")
                
                # Check if there's a next page link
                if not self._has_next_page(soup):
                    logger.info("No next page found. Scraping complete.")
                    break
                
                page += 1
                time.sleep(1)  # Be respectful with requests
                
            except requests.RequestException as e:
                logger.error(f"Error fetching page {page}: {e}")
                break
        
        logger.info(f"Total rows extracted: {len(self.all_data)}")
        return self.all_data
    
    def _extract_table_rows(self, soup: BeautifulSoup) -> List[Dict]:
        """Extract table rows from the page"""
        rows_data = []
        
        # Find the main table
        table = soup.find('table', class_='compound-processings-list') or soup.find('table', class_='table') or soup.find('table')
        
        if not table:
            logger.warning("No table found on page")
            return rows_data
        
        # Get table headers
        headers = []
        thead = table.find('thead')
        if thead:
            # Get the first row of headers (skip the search row)
            header_rows = thead.find_all('tr')
            if header_rows:
                header_cells = header_rows[0].find_all('th')
                headers = [th.get_text(strip=True) for th in header_cells]
        
        if not headers:
            # Try to get headers from first row if no thead
            first_row = table.find('tr')
            if first_row:
                header_cells = first_row.find_all(['th', 'td'])
                headers = [cell.get_text(strip=True) for cell in header_cells]
        
        logger.info(f"Table headers: {headers}")
        
        # Get table body rows
        tbody = table.find('tbody')
        if tbody:
            rows = tbody.find_all('tr')
        else:
            rows = table.find_all('tr')[1:]  # Skip header row if no tbody
        
        # Extract data from each row
        for row in rows:
            # Skip category header rows (class="class-head")
            if row.get('class') and 'class-head' in row.get('class'):
                logger.debug(f"Skipping category header row")
                continue
            
            cells = row.find_all('td')
            if not cells:
                continue
            
            cell_values = [cell.get_text(strip=True) for cell in cells]
            
            # Create dictionary mapping headers to values
            if len(cell_values) > 0:
                row_dict = {}
                for i, header in enumerate(headers):
                    row_dict[header] = cell_values[i] if i < len(cell_values) else ""
                
                # Also store raw cell values if headers are missing
                if not headers:
                    row_dict = {f'Column_{i}': val for i, val in enumerate(cell_values)}
                
                # Only add rows that have meaningful data
                if any(row_dict.values()):
                    rows_data.append(row_dict)
        
        return rows_data
    
    def _has_next_page(self, soup: BeautifulSoup) -> bool:
        """Check if there's a next page button/link"""
        # Look for link with rel="next" attribute (most reliable)
        next_link = soup.find('a', attrs={'rel': 'next'})
        if next_link and next_link.get('href'):
            return True
        
        # Look for pagination elements
        pagination = soup.find('nav', class_='pagination') or soup.find('div', class_='pagination') or soup.find('ul', class_='pagination')
        if pagination:
            # Look for next page link by rel attribute
            next_link = pagination.find('a', attrs={'rel': 'next'})
            if next_link and next_link.get('href'):
                return True
            
            # Look for "Next" text (with or without special characters)
            next_link = pagination.find('a', string=lambda x: x and 'Next' in x)
            if next_link and next_link.get('href'):
                return True
        
        return False
    
    def save_to_csv(self, filename: str = 'phenol_retention_factors.csv') -> bool:
        """Save extracted data to CSV file"""
        if not self.all_data:
            logger.warning("No data to save")
            return False
        
        try:
            # Clean data by removing unwanted columns
            cleaned_data = self._clean_data(self.all_data)
            
            if not cleaned_data:
                logger.warning("No data to save after cleaning")
                return False
            
            # Get all unique keys from all dictionaries
            all_keys = set()
            for row in cleaned_data:
                all_keys.update(row.keys())
            
            # Define preferred column order
            preferred_order = ['Name', 'Process', '# of foods', '# of data']
            fieldnames = [col for col in preferred_order if col in all_keys]
            # Add any remaining columns
            for col in sorted(list(all_keys)):
                if col not in fieldnames:
                    fieldnames.append(col)
            
            with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(cleaned_data)
            
            logger.info(f"Data saved to {filename} ({len(cleaned_data)} rows)")
            return True
            
        except Exception as e:
            logger.error(f"Error saving to CSV: {e}")
            return False
    
    def save_to_json(self, filename: str = 'phenol_retention_factors.json') -> bool:
        """Save extracted data to JSON file"""
        if not self.all_data:
            logger.warning("No data to save")
            return False
        
        try:
            import json
            cleaned_data = self._clean_data(self.all_data)
            
            with open(filename, 'w', encoding='utf-8') as jsonfile:
                json.dump(cleaned_data, jsonfile, indent=2, ensure_ascii=False)
            
            logger.info(f"Data saved to {filename} ({len(cleaned_data)} rows)")
            return True
            
        except Exception as e:
            logger.error(f"Error saving to JSON: {e}")
            return False
    
    def _clean_data(self, data: List[Dict]) -> List[Dict]:
        """Remove unwanted columns from extracted data"""
        cleaned = []
        
        # Define columns to keep (core data columns)
        keep_columns = {'Name', 'Process', '# of foods', '# of data'}
        
        for row in data:
            cleaned_row = {}
            for key, value in row.items():
                # Keep main columns
                if key in keep_columns:
                    cleaned_row[key] = value
                # Skip empty columns, UI elements, and search filters
                elif key and not key.startswith('Search') and 'SearchClear' not in key:
                    if value and value.strip() and value not in ['', ' ']:
                        # Only keep if it has meaningful content
                        cleaned_row[key] = value
            
            # Only add row if it has the main columns
            if cleaned_row.get('Name') or cleaned_row.get('Process'):
                cleaned.append(cleaned_row)
        
        return cleaned
    
    def print_summary(self):
        """Print a summary of extracted data"""
        if not self.all_data:
            print("No data extracted")
            return
        
        print(f"\n{'='*80}")
        print(f"PHENOL RETENTION FACTORS SCRAPING SUMMARY")
        print(f"{'='*80}")
        print(f"Total rows extracted: {len(self.all_data)}")
        
        if self.all_data:
            print(f"\nFirst row sample:")
            first_row = self.all_data[0]
            for key, value in first_row.items():
                print(f"  {key}: {value}")
            
            print(f"\nTotal columns: {len(self.all_data[0])}")
        
        print(f"{'='*80}\n")


def main():
    """Main execution function"""
    print("Starting Phenol Explorer Scraper...")
    print("URL: http://phenol-explorer.eu/retention-factors/polyphenols")
    
    scraper = PhenolTableScraper()
    
    # Scrape all pages
    data = scraper.scrape_all_pages()
    
    # Print summary
    scraper.print_summary()
    
    # Save to both CSV and JSON
    if data:
        scraper.save_to_csv('phenol_retention_factors.csv')
        scraper.save_to_json('phenol_retention_factors.json')
        print("\nData saved successfully!")
    else:
        print("\nNo data was scraped.")


if __name__ == "__main__":
    main()
