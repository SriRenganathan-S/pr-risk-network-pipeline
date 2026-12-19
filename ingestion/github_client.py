#!/usr/bin/env python3
import os
import time

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
BASE_URL = "https://api.github.com"

HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

# Create a session with automatic retries for transient network issues
session = requests.Session()
retry_strategy = Retry(
    total=5,
    backoff_factor=2,  # waits 2s, 4s, 8s, 16s, 32s between retries
    status_forcelist=[500, 502, 503, 504],
    allowed_methods=["GET"],
)
adapter = HTTPAdapter(max_retries=retry_strategy)
session.mount("https://", adapter)
session.mount("http://", adapter)


def check_rate_limit():
    """Check how many API calls we have left before hitting GitHub's main hourly rate limit."""
    response = session.get(f"{BASE_URL}/rate_limit", headers=HEADERS, timeout=30)
    data = response.json()
    remaining = data["rate"]["remaining"]
    reset_time = data["rate"]["reset"]
    return remaining, reset_time


def wait_if_rate_limited(remaining_threshold=5):
    """If we're close to the main hourly rate limit, pause until GitHub resets it."""
    remaining, reset_time = check_rate_limit()
    if remaining <= remaining_threshold:
        wait_seconds = max(reset_time - time.time(), 0) + 5
        print(f"Rate limit low ({remaining} left). Waiting {int(wait_seconds)}s...")
        time.sleep(wait_seconds)


def get_paginated(url, params=None, max_attempts=3):
    """
    Fetch ALL pages of results from a GitHub API endpoint.
    Handles three separate failure modes:
      1. Main hourly rate limit (checked proactively via wait_if_rate_limited)
      2. Secondary/abuse rate limit (403 - GitHub blocks bursts of requests,
         not reflected in the main rate limit counter)
      3. Network errors (timeouts, dropped connections)
    """
    if params is None:
        params = {}
    params["per_page"] = 100

    all_results = []
    page = 1

    while True:
        wait_if_rate_limited()
        params["page"] = page

        response = None
        for attempt in range(1, max_attempts + 1):
            try:
                response = session.get(url, headers=HEADERS, params=params, timeout=30)
            except requests.exceptions.RequestException as e:
                print(f"  Network error (attempt {attempt}/{max_attempts}): {e}")
                if attempt == max_attempts:
                    print(f"  Giving up on this page after {max_attempts} attempts. Skipping.")
                    return all_results
                time.sleep(5 * attempt)
                continue

            # Secondary rate limit (abuse detection) - back off significantly and retry
            if response.status_code == 403 and "rate limit" in response.text.lower():
                wait_time = 60 * attempt
                print(
                    f"  Secondary rate limit hit (attempt {attempt}/{max_attempts}). "
                    f"Waiting {wait_time}s before retrying..."
                )
                time.sleep(wait_time)
                continue

            break  # got a response that isn't a retry-able error

        if response.status_code != 200:
            print(f"Error {response.status_code} fetching {url}: {response.text}")
            break

        data = response.json()
        if not data:
            break

        all_results.extend(data)
        print(f"  Fetched page {page} ({len(data)} items) from {url}")

        if len(data) < 100:
            break

        page += 1

    return all_results
