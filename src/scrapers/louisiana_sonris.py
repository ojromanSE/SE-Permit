"""
Louisiana SONRIS (Strategic Online Natural Resources Information System) Scraper

Targets:
  - SONRIS Lite: https://sonlite.dnr.state.la.us/sundown/cart_prod/cart_con_wellinfo1
  - Well permit search
  - Production data
  - Completion reports

Key Louisiana parishes for oil/gas:
  - Caddo, DeSoto, Bossier (Haynesville Shale)
  - Sabine, Natchitoches (Haynesville / Cotton Valley)
  - Calcasieu, Cameron, Vermilion (Gulf Coast)
  - Plaquemines, St. Bernard (Gulf Coast)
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

CACHE_DIR = Path(__file__).parent.parent.parent / "data" / "cache" / "louisiana_sonris"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Key Louisiana parishes and their SONRIS codes
LA_PARISH_CODES = {
    "CADDO": "017", "DESOTO": "031", "BOSSIER": "015",
    "SABINE": "085", "NATCHITOCHES": "069", "RED RIVER": "081",
    "BIENVILLE": "013", "CLAIBORNE": "027", "WEBSTER": "119",
    "LINCOLN": "061", "UNION": "111", "JACKSON": "049",
    "CALCASIEU": "019", "CAMERON": "023", "VERMILION": "113",
    "IBERIA": "045", "ST. MARY": "101", "TERREBONNE": "109",
    "LAFOURCHE": "057", "PLAQUEMINES": "075", "ST. BERNARD": "087",
    "ASSUMPTION": "007", "ST. MARTIN": "099",
}

# Formation targets in Louisiana
LA_FORMATIONS = [
    "Haynesville", "Bossier", "Cotton Valley", "Tuscaloosa Marine Shale",
    "Austin Chalk", "Wilcox", "Frio", "Miocene",
]

BASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Market Intelligence Research Bot)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9",
}


class LouisianaSonrisScraper:
    """Scraper for Louisiana SONRIS public well and permit data."""

    def __init__(self, rate_limit: float = 2.0):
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
    # Well / Permit Search
    # ────────────────────────────────────────────────────────────────
    def scrape_permits(
        self,
        parish: str = None,
        operator: str = None,
        start_date: str = None,
        end_date: str = None,
        serial_number: str = None,
    ) -> pd.DataFrame:
        """
        Query SONRIS for well permits.

        Args:
            parish: Louisiana parish name
            operator: Operator name search
            start_date: MM/DD/YYYY
            end_date: MM/DD/YYYY
            serial_number: Well serial number
        """
        url = "https://sonlite.dnr.state.la.us/sundown/cart_prod/cart_con_wellinfo1"

        if not start_date:
            start_date = (datetime.now() - timedelta(days=90)).strftime("%m/%d/%Y")
        if not end_date:
            end_date = datetime.now().strftime("%m/%d/%Y")

        form_data = {
            "V_PARISH": LA_PARISH_CODES.get(parish.upper(), "") if parish else "",
            "V_ESSION_6": "",
            "V_OPERATOR": operator or "",
            "V_WELL_SERIAL": serial_number or "",
            "V_FROM_DATE": start_date,
            "V_TO_DATE": end_date,
            "V_STATUS": "",
            "V_WELL_TYPE": "",
        }

        logger.info(f"Scraping LA permits: parish={parish}, {start_date}-{end_date}")

        try:
            resp = self._post(url, data=form_data)
            return self._parse_sonris_well_results(resp.text)
        except Exception as e:
            logger.error(f"LA permit scrape failed: {e}")
            return pd.DataFrame()

    def _parse_sonris_well_results(self, html: str) -> pd.DataFrame:
        """Parse SONRIS well search results HTML."""
        soup = BeautifulSoup(html, "html.parser")

        # SONRIS uses various table formats
        tables = soup.find_all("table")
        for table in tables:
            rows_data = []
            rows = table.find_all("tr")
            if len(rows) < 2:
                continue

            headers = [th.get_text(strip=True) for th in rows[0].find_all(["th", "td"])]
            if not any(
                kw in " ".join(headers).lower()
                for kw in ["serial", "operator", "parish", "well"]
            ):
                continue

            for tr in rows[1:]:
                cells = [td.get_text(strip=True) for td in tr.find_all("td")]
                if cells and len(cells) >= 3:
                    rows_data.append(cells)

            if rows_data:
                df = pd.DataFrame(
                    rows_data, columns=headers[:len(rows_data[0])] if headers else None
                )
                return self._normalize_la_permits(df)

        logger.warning("No well results table found in SONRIS response")
        return pd.DataFrame()

    def _normalize_la_permits(self, df: pd.DataFrame) -> pd.DataFrame:
        """Normalize Louisiana permit data to standard schema."""
        column_map = {
            "Well Serial No": "permit_id",
            "Well Serial": "permit_id",
            "Serial Number": "permit_id",
            "API Number": "api_number",
            "Operator": "operator",
            "Operator Name": "operator",
            "Parish": "county",  # Map parish -> county for unified schema
            "Well Name": "lease_name",
            "Well No": "well_number",
            "Permit Date": "date_filed",
            "Date Permitted": "date_filed",
            "Spud Date": "spud_date",
            "Status": "status",
            "Well Type": "permit_type",
            "Field": "field_name",
            "Total Depth": "planned_depth_ft",
        }
        df = df.rename(columns={k: v for k, v in column_map.items() if k in df.columns})
        df["source"] = "LA_SONRIS"
        df["state"] = "LA"
        return df

    # ────────────────────────────────────────────────────────────────
    # Production Data
    # ────────────────────────────────────────────────────────────────
    def scrape_production(
        self,
        serial_number: str = None,
        parish: str = None,
        operator: str = None,
    ) -> pd.DataFrame:
        """
        Query SONRIS for well production data.

        Args:
            serial_number: Well serial number for specific well
            parish: Parish name for area search
            operator: Operator name
        """
        url = "https://sonlite.dnr.state.la.us/sundown/cart_prod/cart_con_prodinfo1"

        form_data = {
            "V_WELL_SERIAL": serial_number or "",
            "V_PARISH": LA_PARISH_CODES.get(parish.upper(), "") if parish else "",
            "V_OPERATOR": operator or "",
        }

        logger.info(f"Scraping LA production: serial={serial_number}, parish={parish}")

        try:
            resp = self._post(url, data=form_data)
            return self._parse_production_results(resp.text)
        except Exception as e:
            logger.error(f"LA production scrape failed: {e}")
            return pd.DataFrame()

    def _parse_production_results(self, html: str) -> pd.DataFrame:
        """Parse SONRIS production results."""
        soup = BeautifulSoup(html, "html.parser")
        tables = soup.find_all("table")

        for table in tables:
            headers = [th.get_text(strip=True) for th in table.find_all(["th"])]
            if any("oil" in h.lower() or "gas" in h.lower() or "prod" in h.lower() for h in headers):
                rows = []
                for tr in table.find_all("tr")[1:]:
                    cells = [td.get_text(strip=True) for td in tr.find_all("td")]
                    if cells and len(cells) >= 3:
                        rows.append(cells)
                if rows:
                    df = pd.DataFrame(rows, columns=headers[:len(rows[0])])
                    df["source"] = "LA_SONRIS"
                    df["state"] = "LA"
                    return df

        return pd.DataFrame()

    # ────────────────────────────────────────────────────────────────
    # Well Scout / Detail Pages
    # ────────────────────────────────────────────────────────────────
    def scrape_well_detail(self, serial_number: str) -> dict:
        """
        Scrape detailed well information from SONRIS well scout page.
        Returns a dict of well attributes.
        """
        url = f"https://sonlite.dnr.state.la.us/sundown/cart_prod/cart_con_wellinfo2?V_WELL_SERIAL={serial_number}"

        logger.info(f"Scraping LA well detail: serial={serial_number}")

        try:
            resp = self._get(url)
            return self._parse_well_detail(resp.text, serial_number)
        except Exception as e:
            logger.error(f"Well detail scrape failed for {serial_number}: {e}")
            return {}

    def _parse_well_detail(self, html: str, serial_number: str) -> dict:
        """Parse well detail page into a dict."""
        soup = BeautifulSoup(html, "html.parser")
        detail = {"serial_number": serial_number, "source": "LA_SONRIS", "state": "LA"}

        # Extract key-value pairs from the page
        for table in soup.find_all("table"):
            rows = table.find_all("tr")
            for row in rows:
                cells = row.find_all(["td", "th"])
                if len(cells) >= 2:
                    key = cells[0].get_text(strip=True).rstrip(":").lower().replace(" ", "_")
                    val = cells[1].get_text(strip=True)
                    if key and val:
                        detail[key] = val

        return detail

    # ────────────────────────────────────────────────────────────────
    # Batch scrape for multiple parishes
    # ────────────────────────────────────────────────────────────────
    def scrape_all_parishes(
        self,
        days_back: int = 90,
        parishes: list = None,
    ) -> pd.DataFrame:
        """
        Scrape permits across all target Louisiana parishes.

        Args:
            days_back: How many days of history.
            parishes: List of parish names. Defaults to all tracked parishes.
        """
        if parishes is None:
            parishes = list(LA_PARISH_CODES.keys())

        start = (datetime.now() - timedelta(days=days_back)).strftime("%m/%d/%Y")
        end = datetime.now().strftime("%m/%d/%Y")

        all_permits = []
        for parish in parishes:
            logger.info(f"Scraping permits for {parish} Parish...")
            try:
                df = self.scrape_permits(parish=parish, start_date=start, end_date=end)
                if not df.empty:
                    all_permits.append(df)
                    logger.info(f"  -> {len(df)} permits found")
            except Exception as e:
                logger.error(f"  -> Failed for {parish}: {e}")

        if all_permits:
            combined = pd.concat(all_permits, ignore_index=True)
            cache_file = CACHE_DIR / f"la_permits_{datetime.now().strftime('%Y%m%d')}.csv"
            combined.to_csv(cache_file, index=False)
            logger.info(f"Cached {len(combined)} LA permits to {cache_file}")
            return combined

        return pd.DataFrame()

    # ────────────────────────────────────────────────────────────────
    # SONRIS Data Downloads (bulk files)
    # ────────────────────────────────────────────────────────────────
    def download_well_file(self, save_dir: str = None) -> Optional[Path]:
        """
        Download bulk well data files from SONRIS.
        Louisiana provides periodic data dumps.
        """
        urls = [
            "https://sonlite.dnr.state.la.us/sundown/cart_prod/cart_con_wellinfo_csv",
        ]
        save_path = Path(save_dir or CACHE_DIR)
        save_path.mkdir(parents=True, exist_ok=True)

        for url in urls:
            filename = f"la_wells_{datetime.now().strftime('%Y%m%d')}.csv"
            filepath = save_path / filename
            logger.info(f"Downloading SONRIS bulk data...")
            try:
                resp = self._get(url)
                filepath.write_bytes(resp.content)
                logger.info(f"Saved to {filepath} ({len(resp.content)} bytes)")
                return filepath
            except Exception as e:
                logger.warning(f"Download failed: {e}")
        return None
