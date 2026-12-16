"""
Yelp business page scraper.

Takes one or more Yelp business URLs and writes a single CSV with, for every
review: the restaurant name, the restaurant's total number of reviews, the
review text, the reviewer and the rating.

Usage:
    python3 yelp_scraper.py "<url>"
    python3 yelp_scraper.py "<url1>" "<url2>" --pages 10 --output reviews.csv

Put the URL in quotes (it contains a "?"). After the briefing the script asks
whether to add more URLs: type Y to begin, or paste another URL.
Requires: selenium, beautifulsoup4, pandas (Chrome must be installed).
"""

import argparse
import re
import time
from datetime import datetime
from urllib.parse import urlparse

import pandas as pd
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options

REVIEWS_PER_PAGE = 10
COLUMNS = ["review_text", "reviewer", "rating"]


class SkipRestaurant(Exception):
    """Raised when the user chooses to skip the current restaurant."""


def make_driver():
    options = Options()
    # Yelp blocks headless Chrome with a bot check, so a normal window is used.
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    return webdriver.Chrome(options=options)


def clean_url(raw):
    """Return a tidy Yelp business URL, or None if the input is not one."""
    raw = raw.strip().strip("\"'<>")
    if not raw:
        return None
    if not re.match(r"^https?://", raw, re.I):
        raw = "https://" + raw
    parts = urlparse(raw)
    host = (parts.hostname or "").lower()
    if not re.search(r"(^|\.)yelp\.[a-z.]+$", host):
        return None
    path = parts.path.rstrip("/")
    if not re.match(r"^(/[a-z]{2})?/biz/[^/]+$", path, re.I):
        return None
    return f"https://{host}{path}"


def wait_for_user(driver):
    """If Yelp shows its human check instead of the page, let the user solve it."""
    while not BeautifulSoup(driver.page_source, "html.parser").find("h1"):
        print("\nYelp is showing a check instead of the restaurant page.")
        print("Look at the Chrome window and complete it (e.g. slide the bar to the end).")
        answer = input("Press Enter here once the restaurant page is showing "
                       "(or type s to skip this restaurant): ")
        if answer.strip().lower() == "s":
            raise SkipRestaurant
        time.sleep(2)


def load_page(driver, url, announce=False):
    driver.get(url)
    time.sleep(4)
    wait_for_user(driver)
    if announce:
        print("\nThanks. Please be patient while we fetch the data.")
        print("We will notify you once we are done fetching.\n")
    # Reviews are lazy-loaded, so scroll down in steps.
    for step in range(1, 9):
        driver.execute_script(f"window.scrollTo(0, document.body.scrollHeight * {step / 8});")
        time.sleep(1.2)
    return BeautifulSoup(driver.page_source, "html.parser")


def parse_page(soup):
    """Return (name, total_reviews, [review dicts]) from one rendered page."""
    h1 = soup.find("h1")
    name = h1.get_text(strip=True) if h1 else None

    # The header only shows "4k", so read the exact count from the page title.
    match = re.search(r"([\d,]+) Reviews", soup.title.get_text() if soup.title else "")
    total = int(match.group(1).replace(",", "")) if match else None

    section = soup.find(attrs={"aria-label": "Recommended Reviews"})
    items = section.find_all("li") if section else []

    reviews = []
    for li in items:
        text = li.select_one('p[class*="comment"]')
        if text is None:
            continue
        reviewer = li.select_one(".user-passport-info a")
        rating = li.select_one('[aria-label$="star rating"]')
        reviews.append({
            "review_text": text.get_text(" ", strip=True),
            "reviewer": reviewer.get_text(strip=True) if reviewer else None,
            "rating": rating["aria-label"].split()[0] if rating else None,
        })
    return name, total, reviews


def clean(df):
    df["review_text"] = (df["review_text"].str.replace(r"\s+", " ", regex=True).str.strip())
    df["reviewer"] = df["reviewer"].str.strip()
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    df = df.dropna(subset=["review_text"])
    df = df[df["review_text"] != ""]
    return df.drop_duplicates(subset=["reviewer", "review_text"]).reset_index(drop=True)


def scrape_restaurant(driver, url, pages, announce):
    """Scrape one restaurant. Returns (DataFrame, stopped) - stopped means abort everything."""
    base = url.split("?")[0]
    name, total, rows, stopped = None, None, [], False

    try:
        for page in range(pages):
            soup = load_page(driver, f"{base}?start={page * REVIEWS_PER_PAGE}",
                             announce=announce and page == 0)
            page_name, page_total, reviews = parse_page(soup)
            if not reviews:
                print(f"No reviews found on page {page + 1}; stopping this restaurant.")
                break
            name, total = name or page_name, total or page_total
            rows.extend(reviews)
            print(f"  Page {page + 1}: {len(rows)} reviews collected")
    except SkipRestaurant:
        print("Skipping this restaurant.")
    except KeyboardInterrupt:
        print("\nStopped by user. Saving what was collected so far.")
        stopped = True
    except WebDriverException:
        print("\nThe Chrome window was closed or stopped responding. "
              "Saving what was collected so far.")
        stopped = True

    if not rows:
        return pd.DataFrame(columns=["restaurant_name", "total_reviews"] + COLUMNS), stopped

    df = clean(pd.DataFrame(rows, columns=COLUMNS))
    df.insert(0, "total_reviews", total)
    df.insert(0, "restaurant_name", name)
    return df, stopped


def scrape(urls, pages):
    """Scrape every URL in one Chrome session and return one combined DataFrame."""
    try:
        driver = make_driver()
    except WebDriverException as e:
        print("\nCould not start Chrome. Make sure Google Chrome is installed "
              "and selenium is up to date (pip install -U selenium).")
        print(f"Details: {str(e).splitlines()[0]}")
        return pd.DataFrame()

    frames = []
    try:
        for i, url in enumerate(urls, start=1):
            print(f"\nRestaurant {i} of {len(urls)}: {url}")
            df, stopped = scrape_restaurant(driver, url, pages, announce=(i == 1))
            if df.empty:
                print("  Nothing collected for this restaurant.")
            else:
                frames.append(df)
                print(f"  Done: {len(df)} reviews from {df['restaurant_name'].iloc[0]}")
            if stopped:
                break
            time.sleep(2)
    finally:
        try:
            driver.quit()
        except WebDriverException:
            pass

    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def save_csv(df, path):
    """Write the CSV; if the file is locked (e.g. open in Excel) use a new name."""
    try:
        df.to_csv(path, index=False, encoding="utf-8-sig")
    except PermissionError:
        path = datetime.now().strftime("yelp_reviews_%Y%m%d_%H%M%S.csv")
        print(f"Could not write to the original file (is it open in Excel?). Using {path} instead.")
        df.to_csv(path, index=False, encoding="utf-8-sig")
    return path


def banner():
    """Explain what is about to happen."""
    print("=" * 60)
    print("   YELP RESTAURANT REVIEW COLLECTOR")
    print("=" * 60)
    print("Please read this carefully before we continue.\n")
    print("We are about to pull high-value information: a restaurant's name,")
    print("its total review count, and what real customers wrote about it.\n")
    print("Here is what will happen next:")
    print("  1. A Google Chrome window will open on its own. Do not close it.")
    print("  2. It may show a check instead of the page. If it does, follow the")
    print("     instructions on screen, for example slide the bar to the end,")
    print("     then come back here and press Enter.")
    print("  3. Chrome will scroll through the page by itself. Just watch.\n")
    print("Rest assured: nothing is being stolen. The script only reads the")
    print("public page you point it to and saves the result as a CSV file on")
    print("your own computer. It never asks for or stores any passwords or")
    print("personal data.\n")


ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth",
            "ninth", "tenth"]


def ordinal(n):
    return ORDINALS[n - 1] if n <= len(ORDINALS) else f"#{n}"


def collect_urls(urls):
    """Let the user add more URLs, or type Y to begin. `urls` may already hold some."""
    if not urls:
        print("No restaurant URL yet. Please paste the first Yelp restaurant URL.")
    else:
        print(f"{len(urls)} URL(s) ready. Type Y and click enter to proceed, or paste another URL "
              f"to add a {ordinal(len(urls) + 1)} one.")

    while True:
        try:
            raw = input("> ").strip()
        except EOFError:           # no keyboard input available: go with what we have
            if urls:
                return urls
            raise

        if raw.lower() in ("y", "yes"):
            if urls:
                return urls
            print("Please paste at least one Yelp restaurant URL first.")
            continue

        url = clean_url(raw)
        if url is None:
            print("That is not a Yelp restaurant page "
                  "(expected something like https://www.yelp.ca/biz/restaurant-name). "
                  "Try again, or type Y and click enter to proceed.")
        elif url in urls:
            print("You already added that one. Paste a different URL, or type Y and click enter to proceed.")
        else:
            urls.append(url)
            print(f"Thank you! The {ordinal(len(urls))} URL has been stored. "
                  f"Type Y and click enter to proceed, or paste a {ordinal(len(urls) + 1)} URL.")


def main():
    parser = argparse.ArgumentParser(description="Scrape reviews from Yelp business pages")
    parser.add_argument("urls", nargs="*", help="Yelp business URLs (https://www.yelp.ca/biz/...)")
    parser.add_argument("--pages", type=int, default=5,
                        help="Review pages per restaurant, 10 reviews each (default 5)")
    parser.add_argument("--output", default="yelp_reviews.csv", help="CSV file to write")
    args = parser.parse_args()
    if args.pages < 1:
        parser.error("--pages must be at least 1")

    try:
        banner()

        urls = []
        for raw in args.urls:
            url = clean_url(raw)
            if url is None:
                print(f"Ignoring invalid URL: {raw}")
            elif url not in urls:
                urls.append(url)
        urls = collect_urls(urls)

        print(f"\nOpening Chrome now for {len(urls)} restaurant(s), keep an eye on it...")
        df = scrape(urls, args.pages)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. Goodbye!")
        return

    if df.empty:
        print("\nSorry, no reviews were collected, so no CSV was written.")
        return

    path = save_csv(df, args.output)
    print(f"\nAll done! Saved {len(df)} reviews "
          f"from {df['restaurant_name'].nunique()} restaurant(s) to {path}")


if __name__ == "__main__":
    main()
