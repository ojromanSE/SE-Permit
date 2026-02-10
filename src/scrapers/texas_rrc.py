"""
Texas Railroad Commission (RRC) Data Scraper

Targets:
  - RRC Online Query System for permits, completions, and production
  - Public GIS data downloads
  - Drilling permit PDFs (W-1 forms)

RRC public endpoints:
  - Permit Query: https://webapps.rrc.texas.gov/WPQ/publicQueryAction.do
  - Completion Query: https://webapps2.rrc.texas.gov/EWA/ewaMain.do
  - Production Query: https://www.rrc.texas.gov/oil-and-gas/research-and-statistics/
  - GIS shapefiles: https://www.rrc.texas.gov/resource-center/research/gis-viewer/
"""

import os
import time
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

CACHE_DIR = Path(__file__).parent.parent.parent / "data" / "cache" / "texas_rrc"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Texas county FIPS codes used by RRC (subset — Permian Basin focus)
TX_COUNTY_CODES = {
    "MIDLAND": "317", "MARTIN": "305", "HOWARD": "227",
    "GLASSCOCK": "173", "REAGAN": "383", "UPTON": "461",
    "ECTOR": "135", "CRANE": "103", "WARD": "475",
    "LOVING": "301", "REEVES": "389", "PECOS": "371",
    "ANDREWS": "003", "WINKLER": "495", "GAINES": "165",
    "DAWSON": "115", "BORDEN": "033", "SCURRY": "415",
    "IRION": "235", "CROCKETT": "105", "TERRELL": "443",
}

# RRC district numbers for the Permian Basin
PERMIAN_DISTRICTS = ["7C", "08", "8A"]

BASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Market Intelligence Research Bot)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9",
}


class TexasRRCScraper:
    """Scraper for Texas Railroad Commission public data."""

    def __init__(self, rate_limit: float = 2.0):
        """
        Args:
            rate_limit: Minimum seconds between requests (be respectful).
        """
        self.session = requests.Session()
        self.session.headers.update(BASE_HEADERS)
        self.rate_limit = rate_limit
        self._last_request = 0.0

    def _throttle(self):
        elapsed = time.time() - self._last_request
        if elapsed < self.rate_limit:
            time.sleep(self.rate_limit - elapsed)
        self._last_request = time.time()

    def _get(self, url: str, params: dict = None) -> requests.Response:
        self._throttle()
        try:
            resp = self.session.get(url, params=params, timeout=30)
            resp.raise_for_status()
            return resp
        except requests.RequestException as e:
            logger.error(f"Request failed: {url} — {e}")
            raise

    def _post(self, url: str, data: dict = None) -> requests.Response:
        self._throttle()
        try:
            resp = self.session.post(url, data=data, timeout=30)
            resp.raise_for_status()
            return resp
        except requests.RequestException as e:
            logger.error(f"POST failed: {url} — {e}")
            raise

    # ────────────────────────────────────────────────────────────────
    # Permit Query (W-1 Drilling Permits)
    # ────────────────────────────────────────────────────────────────
    def scrape_permits(
        self,
        county: str = None,
        district: str = None,
        start_date: str = None,
        end_date: str = None,
        operator: str = None,
    ) -> pd.DataFrame:
        """
        Scrape drilling permit data from the RRC permit query system.

        Args:
            county: Texas county name (e.g. "MIDLAND")
            district: RRC district (e.g. "08")
            start_date: MMDDYYYY format
            end_date: MMDDYYYY format
            operator: Operator name search string
        """
        url = "https://webapps.rrc.texas.gov/WPQ/publicQueryAction.do"

        if not start_date:
            start_date = (datetime.now() - timedelta(days=90)).strftime("%m%d%Y")
        if not end_date:
            end_date = datetime.now().strftime("%m%d%Y")

        form_data = {
            "methodToCall": "submitForm",
            "searchType": "permitquery",
            "startDate": start_date,
            "endDate": end_date,
            "countyCode": TX_COUNTY_CODES.get(county.upper(), "") if county else "",
            "districtCode": district or "",
            "operatorName": operator or "",
            "pageSize": "500",
        }

        logger.info(f"Scraping TX permits: county={county}, {start_date}-{end_date}")

        try:
            resp = self._post(url, data=form_data)
            return self._parse_permit_results(resp.text)
        except Exception as e:
            logger.error(f"Permit scrape failed: {e}")
            return pd.DataFrame()

    def _parse_permit_results(self, html: str) -> pd.DataFrame:
        """Parse the RRC permit query HTML results table."""
        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table", {"class": "DataGrid"})
        if not table:
            table = soup.find("table", id=lambda x: x and "result" in x.lower())
        if not table:
            logger.warning("No results table found in permit response")
            return pd.DataFrame()

        rows = []
        headers = []
        for th in table.find_all("th"):
            headers.append(th.get_text(strip=True))

        for tr in table.find_all("tr")[1:]:
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if cells and len(cells) >= 3:
                rows.append(cells)

        if not rows:
            return pd.DataFrame()

        df = pd.DataFrame(rows, columns=headers[:len(rows[0])] if headers else None)
        return self._normalize_permits(df)

    def _normalize_permits(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalize scraped permit data to standard schema."""
        column_map = {
            "Permit #": "permit_id",
            "Permit Number": "permit_id",
            "API Number": "api_number",
            "API No.": "api_number",
            "Operator": "operator",
            "Operator Name": "operator",
            "County": "county",
            "District": "district",
            "Lease Name": "lease_name",
            "Well No.": "well_number",
            "Well Number": "well_number",
            "Filed Date": "date_filed",
            "Date Filed": "date_filed",
            "Approved Date": "date_approved",
            "Status": "status",
            "Permit Type": "permit_type",
            "Total Depth": "planned_depth_ft",
        }
        df = df.rename(columns={k: v for k, v in column_map.items() if k in df.columns})
        df["source"] = "TX_RRC"
        df["state"] = "TX"
        return df

    # ────────────────────────────────────────────────────────────────
    # Completion / W-2 Data
    # ────────────────────────────────────────────────────────────────
    def scrape_completions(
        self,
        county: str = None,
        district: str = None,
        start_date: str = None,
        end_date: str = None,
    ) -> pd.DataFrame:
        """
        Scrape completion data from the RRC system.
        Completions include lateral length, depth, formation, etc.
        """
        url = "https://webapps2.rrc.texas.gov/EWA/ewaMain.do"

        if not start_date:
            start_date = (datetime.now() - timedelta(days=180)).strftime("%m/%d/%Y")
        if not end_date:
            end_date = datetime.now().strftime("%m/%d/%Y")

        form_data = {
            "methodToCall": "search",
            "searchType": "completion",
            "startDate": start_date,
            "endDate": end_date,
            "countyCode": TX_COUNTY_CODES.get(county.upper(), "") if county else "",
            "districtCode": district or "",
        }

        logger.info(f"Scraping TX completions: county={county}, {start_date}-{end_date}")

        try:
            resp = self._post(url, data=form_data)
            return self._parse_completion_results(resp.text)
        except Exception as e:
            logger.error(f"Completion scrape failed: {e}")
            return pd.DataFrame()

    def _parse_completion_results(self, html: str) -> pd.DataFrame:
        """Parse completion query results."""
        soup = BeautifulSoup(html, "html.parser")
        tables = soup.find_all("table")

        for table in tables:
            headers = [th.get_text(strip=True) for th in table.find_all("th")]
            if any("api" in h.lower() or "operator" in h.lower() for h in headers):
                rows = []
                for tr in table.find_all("tr")[1:]:
                    cells = [td.get_text(strip=True) for td in tr.find_all("td")]
                    if cells and len(cells) >= 3:
                        rows.append(cells)
                if rows:
                    df = pd.DataFrame(rows, columns=headers[:len(rows[0])])
                    return self._normalize_completions(df)

        logger.warning("No completion results table found")
        return pd.DataFrame()

    def _normalize_completions(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalize completion data to standard schema."""
        column_map = {
            "API Number": "api_number",
            "API No.": "api_number",
            "Operator": "operator",
            "Operator Name": "operator",
            "County": "county",
            "Lease Name": "lease_name",
            "Well No.": "well_number",
            "Completion Date": "completion_date",
            "Date Completed": "completion_date",
            "Formation": "formation",
            "Total Depth": "true_vertical_depth_ft",
            "Lateral Length": "lateral_length_ft",
        }
        df = df.rename(columns={k: v for k, v in column_map.items() if k in df.columns})
        df["source"] = "TX_RRC"
        df["state"] = "TX"
        return df

    # ────────────────────────────────────────────────────────────────
    # Production Data (Monthly queries)
    # ────────────────────────────────────────────────────────────────
    def scrape_production(
        self,
        api_number: str = None,
        lease_number: str = None,
        county: str = None,
        district: str = None,
    ) -> pd.DataFrame:
        """
        Query production data from the RRC production query system.
        Can search by API number, lease number, or county.
        """
        url = "https://webapps2.rrc.texas.gov/EWA/ewaMain.do"

        form_data = {
            "methodToCall": "search",
            "searchType": "prodquery",
            "apiNo": api_number or "",
            "leaseNo": lease_number or "",
            "countyCode": TX_COUNTY_CODES.get(county.upper(), "") if county else "",
            "districtCode": district or "",
        }

        logger.info(f"Scraping TX production: api={api_number}, county={county}")

        try:
            resp = self._post(url, data=form_data)
            return self._parse_production_results(resp.text)
        except Exception as e:
            logger.error(f"Production scrape failed: {e}")
            return pd.DataFrame()

    def _parse_production_results(self, html: str) -> pd.DataFrame:
        """Parse production query results."""
        soup = BeautifulSoup(html, "html.parser")
        tables = soup.find_all("table")

        for table in tables:
            headers = [th.get_text(strip=True) for th in table.find_all("th")]
            if any("prod" in h.lower() or "oil" in h.lower() for h in headers):
                rows = []
                for tr in table.find_all("tr")[1:]:
                    cells = [td.get_text(strip=True) for td in tr.find_all("td")]
                    if cells and len(cells) >= 3:
                        rows.append(cells)
                if rows:
                    df = pd.DataFrame(rows, columns=headers[:len(rows[0])])
                    df["source"] = "TX_RRC"
                    df["state"] = "TX"
                    return df

        return pd.DataFrame()

    # ────────────────────────────────────────────────────────────────
    # Bulk CSV Downloads (RRC public data files)
    # ────────────────────────────────────────────────────────────────
    def download_permit_master_file(self, save_dir: str = None) -> Optional[Path]:
        """
        Download the RRC permit master file (DBF/CSV).
        Available at: https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/
        """
        urls = [
            "https://www.rrc.texas.gov/media/wqjnmxdl/daf802.csv",
            "https://www.rrc.texas.gov/media/gzwn5wpn/wc_permit.csv",
        ]
        save_path = Path(save_dir or CACHE_DIR)
        save_path.mkdir(parents=True, exist_ok=True)

        for url in urls:
            filename = url.split("/")[-1]
            filepath = save_path / filename
            logger.info(f"Downloading RRC data file: {filename}")
            try:
                resp = self._get(url)
                filepath.write_bytes(resp.content)
                logger.info(f"Saved to {filepath} ({len(resp.content)} bytes)")
                return filepath
            except Exception as e:
                logger.warning(f"Download failed for {url}: {e}")
                continue
        return None

    # ────────────────────────────────────────────────────────────────
    # Batch scrape for multiple counties
    # ────────────────────────────────────────────────────────────────
    def scrape_permian_permits(
        self,
        days_back: int = 90,
        counties: list = None,
    ) -> pd.DataFrame:
        """
        Scrape permits across all Permian Basin counties.

        Args:
            days_back: How many days of history to pull.
            counties: List of county names. Defaults to all Permian counties.
        """
        if counties is None:
            counties = list(TX_COUNTY_CODES.keys())

        start = (datetime.now() - timedelta(days=days_back)).strftime("%m%d%Y")
        end = datetime.now().strftime("%m%d%Y")

        all_permits = []
        for county in counties:
            logger.info(f"Scraping permits for {county} County...")
            try:
                df = self.scrape_permits(county=county, start_date=start, end_date=end)
                if not df.empty:
                    all_permits.append(df)
                    logger.info(f"  -> {len(df)} permits found")
            except Exception as e:
                logger.error(f"  -> Failed for {county}: {e}")

        if all_permits:
            combined = pd.concat(all_permits, ignore_index=True)
            # Cache results
            cache_file = CACHE_DIR / f"tx_permits_{datetime.now().strftime('%Y%m%d')}.csv"
            combined.to_csv(cache_file, index=False)
            logger.info(f"Cached {len(combined)} permits to {cache_file}")
            return combined

        return pd.DataFrame()

    def scrape_permian_completions(
        self,
        days_back: int = 180,
        counties: list = None,
    ) -> pd.DataFrame:
        """Scrape completions across Permian Basin counties."""
        if counties is None:
            counties = list(TX_COUNTY_CODES.keys())

        start = (datetime.now() - timedelta(days=days_back)).strftime("%m/%d/%Y")
        end = datetime.now().strftime("%m/%d/%Y")

        all_completions = []
        for county in counties:
            logger.info(f"Scraping completions for {county} County...")
            try:
                df = self.scrape_completions(county=county, start_date=start, end_date=end)
                if not df.empty:
                    all_completions.append(df)
            except Exception as e:
                logger.error(f"  -> Failed for {county}: {e}")

        if all_completions:
            combined = pd.concat(all_completions, ignore_index=True)
            cache_file = CACHE_DIR / f"tx_completions_{datetime.now().strftime('%Y%m%d')}.csv"
            combined.to_csv(cache_file, index=False)
            return combined

        return pd.DataFrame()
