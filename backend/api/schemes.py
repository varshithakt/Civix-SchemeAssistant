from typing import Optional, Dict, Any, List
import re
import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from database.db import db_repo
from eligibility.matcher import find_matching_schemes
from nlp.explanation import simplify_scheme_language
from nlp.embeddings import embedding_engine
from api.documents import STORED_DOCUMENTS
from scraper.scheme_scraper import scrape_all_schemes

router = APIRouter(prefix="/api/schemes", tags=["Schemes"])


class MatchRequest(BaseModel):
    profile: Dict[str, Any]
    query: Optional[str] = ""


@router.get("/")
def get_all_schemes(category: Optional[str] = None):
    if category:
        return {"schemes": db_repo.search_by_category(category)}
    return {"schemes": db_repo.get_all()}


@router.post("/scrape")
def scrape_schemes_from_web():
    """
    Runs the live web scraper against official government scheme websites,
    updates schemes.json with extracted metadata/highlights, reloads the repo,
    and re-indexes semantic vector embeddings.
    """
    summary = scrape_all_schemes()
    db_repo.load_schemes()
    schemes = db_repo.get_all()
    embedding_engine.index_schemes(schemes)
    return {
        "message": f"Scraped {summary['live_count']}/{summary['total']} official government portals live.",
        "summary": summary,
        "schemes": schemes,
    }


@router.get("/verify-portals")
def verify_official_portals():
    """Checks live reachability and page titles of the official government portal URLs."""
    schemes = db_repo.get_all()
    results = []
    with httpx.Client(timeout=4.0, follow_redirects=True) as client:
        for s in schemes:
            url = s.get("apply_url") or s.get("source_url")
            status = "unreachable"
            http_code = None
            page_title = None
            try:
                resp = client.get(url, headers={"User-Agent": "Mozilla/5.0"})
                http_code = resp.status_code
                if resp.status_code < 400:
                    status = "live"
                m = re.search(r"<title[^>]*>(.*?)</title>", resp.text, re.IGNORECASE | re.DOTALL)
                if m:
                    page_title = re.sub(r"\s+", " ", m.group(1)).strip()[:120]
            except Exception as exc:
                status = f"offline_or_blocked: {type(exc).__name__}"
            results.append({
                "id": s["id"],
                "name": s["name"],
                "portal_name": s.get("portal_name"),
                "apply_url": url,
                "status": status,
                "http_code": http_code,
                "page_title": page_title,
            })
    return {"portals": results}


@router.get("/{scheme_id}")
def get_scheme_detail(scheme_id: str):
    scheme = db_repo.get_by_id(scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")
        
    simplified = simplify_scheme_language(scheme)
    return {
        "scheme": scheme,
        "simplified_language": simplified
    }


@router.post("/match")
def match_user_schemes(req: MatchRequest):
    all_schemes = db_repo.get_all()
    user_profile = req.profile
    query_text = req.query or ""

    matches = find_matching_schemes(
        user_profile=user_profile,
        query_text=query_text,
        all_schemes=all_schemes,
        user_documents=STORED_DOCUMENTS
    )

    return {
        "query": query_text,
        "profile_used": user_profile,
        "total_schemes_evaluated": len(all_schemes),
        "results": matches
    }
