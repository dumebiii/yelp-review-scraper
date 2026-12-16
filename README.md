# Yelp Review Scraper (learning project)

A command-line tool that opens Yelp restaurant pages in Chrome with Selenium, reads the reviews with BeautifulSoup and saves them to one clean CSV with pandas.

I built it for the Machine Learning I exam at George Brown Polytechnic (October 2026), to practise collecting real-world text data for a machine learning pipeline.

> **Please read first.** This is a learning exercise. Yelp's Terms of Service do not allow scraping, and Yelp offers an official [Fusion API](https://docs.developer.yelp.com/) for real projects. No scraped data is included in this repository. If you run the code, keep it small, keep the output private, and respect the site's terms and robots.txt.

## What it does

For each Yelp business URL you give it, the script collects one row per review:

| Column | Example meaning |
|---|---|
| `restaurant_name` | Name from the page heading |
| `total_reviews` | Exact review count, read from the page title (the header only shows "4k") |
| `review_text` | The review, with whitespace cleaned |
| `reviewer` | Reviewer display name |
| `rating` | Star rating, 1–5 |

## How it works

1. **Validate the URLs.** `clean_url()` accepts only `yelp.*/biz/...` addresses and strips tracking parameters.
2. **Open a real Chrome window.** Yelp blocks headless browsers, so the script opens a visible window. If Yelp shows a human check, the script pauses and asks *you* to complete it, then carries on. It never tries to solve the check itself.
3. **Let the page load.** Reviews load lazily, so the script scrolls the page in steps before reading it.
4. **Parse.** BeautifulSoup finds the "Recommended Reviews" section and pulls the text, reviewer and rating from each review.
5. **Paginate.** It moves through `?start=10, 20, ...` up to `--pages` pages per restaurant, and stops early when a page has no reviews.
6. **Clean and save.** pandas normalises whitespace, converts ratings to numbers, drops empty and duplicate reviews and writes the CSV. If the file is open in Excel, it saves under a new name instead of crashing.

The terminal also lets you skip a restaurant, stop at any time while keeping what was collected, and add more URLs before starting.

## Run it

Requires Python 3.10+ and Google Chrome.

```bash
pip install -r requirements.txt
python yelp_scraper.py "https://www.yelp.ca/biz/<restaurant>"
python yelp_scraper.py "<url1>" "<url2>" --pages 10 --output reviews.csv
```

Put each URL in quotes, because it can contain a `?`.

| Option | Default | Meaning |
|---|---|---|
| `urls` | asked for at the prompt | One or more Yelp business URLs |
| `--pages` | 5 | Review pages per restaurant (10 reviews each) |
| `--output` | `yelp_reviews.csv` | CSV file to write |

## What I learned

- **Dynamic pages need a browser.** The reviews aren't in the first HTML response, so `requests` alone returns nothing useful. Selenium renders the page, and scrolling triggers the lazy loading.
- **Scrapers are fragile.** The parser depends on Yelp's class names and `aria-label`s, which can change at any time. A first-party API is the reliable route for anything real.
- **Clean at the source.** Fixing whitespace, types and duplicates as the data is collected saves work in the modelling step.
- **Design for the person running it.** Clear prompts, a skip option and a safe stop matter as much as the parsing code.

## Tech

Python · Selenium · BeautifulSoup · pandas · argparse
