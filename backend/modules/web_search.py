import urllib.parse
import requests
import re
import html
from backend.app import logger

def clean_html(raw_html: str) -> str:
    """Removes HTML tags and unescapes HTML entities."""
    clean_r = re.compile('<.*?>')
    text = re.sub(clean_r, '', raw_html)
    return html.unescape(text).strip()

def search_duckduckgo(query: str, num_results: int = 4) -> list:
    """Queries DuckDuckGo HTML version and returns a list of results (title, link, snippet)."""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36"
    }
    url = "https://html.duckduckgo.com/html/"
    
    try:
        logger.info(f"Performing DuckDuckGo search for: '{query}'")
        res = requests.post(url, data={'q': query}, headers=headers, timeout=10)
        if res.status_code != 200:
            logger.error(f"DuckDuckGo search returned HTTP status code: {res.status_code}")
            return []
            
        html_content = res.text
        
        # Regex to find title link and snippet directly
        pattern = r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?<a[^>]*class="result__snippet"[^>]*>(.*?)</a>'
        matches = re.findall(pattern, html_content, re.DOTALL)
        
        results = []
        for link, title, snippet in matches:
            if len(results) >= num_results:
                break
                
            link = link.strip()
            
            # Skip advertisement results/sponsored links
            if "y.js" in link or "ad_domain" in link:
                continue
                
            title_text = clean_html(title)
            snippet_text = clean_html(snippet)
            
            # Resolve redirect URLs (DDG sometimes uses /l/?kh=-1&uddg=URL)
            if "uddg=" in link:
                parsed_link = urllib.parse.parse_qs(urllib.parse.urlparse(link).query)
                if "uddg" in parsed_link:
                    link = parsed_link["uddg"][0]
                    
            results.append({
                "title": title_text,
                "link": link,
                "snippet": snippet_text
            })
            
        return results
        
    except Exception as e:
        logger.error(f"Error during DuckDuckGo search execution: {e}")
        return []

def search_web_and_summarize(query: str) -> str:
    """Searches the web and returns a markdown formatted string of results."""
    results = search_duckduckgo(query)
    if not results:
        return "I'm sorry, I couldn't find any search results for that query."
        
    summary = f"### Web Search Results for '{query}':\n\n"
    for i, res in enumerate(results, 1):
        summary += f"{i}. **[{res['title']}]({res['link']})**\n"
        summary += f"   _{res['snippet']}_\n\n"
    return summary
