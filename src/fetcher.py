import os
import re
import time
import hashlib
import logging
import requests
import trafilatura
import wikipediaapi
from duckduckgo_search import DDGS  # Corrected import for compatibility
from urllib.parse import urlparse

# --- CONFIGURATION ---
CACHE_DIR = "cache_content"
SEARCH_LIMIT = 60  # Total searches allowed per app run to prevent resource waste
if not os.path.exists(CACHE_DIR):
    os.makedirs(CACHE_DIR)

# Setup Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - 🤖 %(message)s', datefmt='%H:%M:%S')
logger = logging.getLogger("Agent")

# --- GLOBAL SESSION TRACKER ---
class SessionState:
    search_count = 0

# --- TOOLS LAYER ---
class KnowledgeTools:
    def __init__(self):
        self.wiki = wikipediaapi.Wikipedia(user_agent='ExamGuide_Agent/2.0', language='en')
        self.headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

    def search_wikipedia(self, query):
        """Tool: Fetches summaries from Wikipedia."""
        if SessionState.search_count >= SEARCH_LIMIT: return None
        SessionState.search_count += 1
        try:
            page = self.wiki.page(query)
            if page.exists() and "may refer to" not in page.summary.lower():
                return page.summary[0:4000]
        except: return None
        return None

    def search_web(self, query, max_results=3):
        """Tool: Deep web search using DuckDuckGo with hard limit check."""
        if SessionState.search_count >= SEARCH_LIMIT:
            logger.warning("🛑 Search Limit Reached. Skipping network request.")
            return []
            
        SessionState.search_count += 1
        try:
            time.sleep(1) 
            with DDGS() as ddgs:
                return [r for r in ddgs.text(query, max_results=max_results)]
        except Exception as e:
            logger.warning(f"Tool Error (DDG): {e}")
            return []

    def download_page(self, url):
        """Tool: Robust content extractor."""
        try:
            domain = urlparse(url).netloc
            if any(x in domain for x in ["youtube", "facebook", "reddit", "twitter"]):
                return None
            
            response = requests.get(url, headers=self.headers, timeout=5)
            if response.status_code != 200: return None
            return trafilatura.extract(response.text, include_comments=False, include_tables=True)
        except: return None

# --- REASONING LAYER ---
class Validator:
    """The 'Critic'. Prevents non-academic content from being saved."""
    
    @staticmethod
    def is_metadata(topic):
        """Denoising Rule: Filters out dates, credits, and hours."""
        topic_clean = topic.strip()
        # Filter dates (03-2022)
        if re.search(r'\d{2}-\d{4}', topic_clean): return True
        # Filter numeric IDs/Credits (3 0 0 3)
        if re.match(r'^[0-9\s]+$', topic_clean): return True
        # Filter Time/Duration
        if re.search(r'\d+\s*(hours?|credits?)', topic_clean, re.IGNORECASE): return True
        return False

    @staticmethod
    def assess_relevance(text, topic):
        if not text or len(text) < 300: return False, "Short"
        if topic.lower() not in text.lower():
            parts = topic.lower().split()
            if not any(p in text.lower() for p in parts if len(p) > 3):
                return False, "Irrelevant"
        return True, "Valid"

# --- AGENT LAYER ---
class ResearchAgent:
    def __init__(self):
        self.tools = KnowledgeTools()
        self.memory = set()

    def execute_task(self, topic):
        # 1. Denoise: Stop if the topic is just metadata
        if Validator.is_metadata(topic):
            logger.info(f"⏭️ Skipping metadata: '{topic}'")
            return ""

        file_hash = hashlib.md5(topic.encode()).hexdigest()
        filepath = os.path.join(CACHE_DIR, f"{file_hash}.txt")

        # 2. Check Memory Cache
        if os.path.exists(filepath):
            with open(filepath, 'r', encoding='utf-8') as f:
                return f.read()

        # 3. Check Hard Limit
        if SessionState.search_count >= SEARCH_LIMIT:
            logger.warning(f"⚠️ Limit reached. Using Local Context for '{topic}'")
            # Fallback: Generate a basic definition to keep the graph functional
            return f"{topic} involves {topic} principles and related structural concepts."
            

        logger.info(f"🔎 Investigating: '{topic}' (Search {SessionState.search_count}/{SEARCH_LIMIT})")
        
        # Strategy loop
        strategies = [
            {"s": "wiki", "q": topic},
            {"s": "web", "q": f"{topic} technical tutorial"}
        ]
        
        for step in strategies:
            content = None
            if step["s"] == "wiki":
                content = self.tools.search_wikipedia(step["q"])
            elif step["s"] == "web":
                results = self.tools.search_web(step["q"])
                for res in results:
                    fetched = self.tools.download_page(res['href'])
                    valid, _ = Validator.assess_relevance(fetched, topic)
                    if valid:
                        content = fetched
                        break
            
            if content:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(content)
                return content

        return ""

# --- EXPORT ---
agent = ResearchAgent()

def fetch_topic_content(topic):
    return agent.execute_task(topic)