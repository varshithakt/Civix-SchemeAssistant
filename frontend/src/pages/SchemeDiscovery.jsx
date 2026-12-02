import React, { useState, useEffect } from 'react';
import { Building2, ExternalLink, ArrowRight, Filter, Search, ShieldCheck, Zap, RefreshCw, Globe } from 'lucide-react';
import { getAllSchemes, matchSchemes, getCurrentProfile, scrapeLiveSchemes } from '../services/api';

export default function SchemeDiscovery({ onSelectScheme, onDirectApply }) {
  const [schemes, setSchemes] = useState([]);
  const [category, setCategory] = useState('');
  const [directOnly, setDirectOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [scraping, setScraping] = useState(false);
  const [scrapeMessage, setScrapeMessage] = useState('');
  const [matchedResults, setMatchedResults] = useState([]);
  const [isEvaluated, setIsEvaluated] = useState(false);

  useEffect(() => {
    fetchSchemes();
  }, [category]);

  const fetchSchemes = async () => {
    setLoading(true);
    try {
      const data = await getAllSchemes(category || null);
      setSchemes(data.schemes || []);
    } catch (err) {
      console.error("Error loading schemes", err);
    } finally {
      setLoading(false);
    }
  };

  const handleRunEligibilityCheck = async () => {
    setLoading(true);
    try {
      const profileData = await getCurrentProfile();
      const matchData = await matchSchemes(profileData.profile || {}, '');
      setMatchedResults(matchData.results || []);
      setIsEvaluated(true);
    } catch (err) {
      alert("Error evaluating eligibility: " + err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleScrapeLive = async () => {
    setScraping(true);
    setScrapeMessage('');
    try {
      const data = await scrapeLiveSchemes();
      setSchemes(data.schemes || []);
      setScrapeMessage(data.message || 'Live web scrape completed.');
      setIsEvaluated(false);
    } catch (err) {
      alert("Error scraping official websites: " + err.message);
    } finally {
      setScraping(false);
    }
  };

  const categories = ["Education", "Agriculture", "Housing", "Disability", "Business", "Women Welfare"];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 16, marginBottom: 20 }}>
        <div>
          <h1 style={{ fontSize: '1.8rem', fontWeight: 700, color: 'var(--gray-900)' }}>
            Government Scheme Directory
          </h1>
          <p style={{ color: 'var(--gray-600)', fontSize: '0.95rem' }}>
            Browse real official government schemes scraped from government portals or evaluate eligibility against your profile.
          </p>
        </div>

        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <button className="btn btn-secondary" onClick={handleScrapeLive} disabled={scraping || loading}>
            <RefreshCw size={16} /> {scraping ? 'Scraping Govt Sites...' : 'Scrape Live from Govt Websites'}
          </button>
          <button className="btn btn-primary" onClick={handleRunEligibilityCheck} disabled={loading || scraping}>
            <ShieldCheck size={16} /> {loading ? 'Evaluating...' : 'Evaluate Eligibility Against Profile'}
          </button>
        </div>
      </div>

      {scrapeMessage && (
        <div className="alert-box" style={{ background: 'var(--primary-light)', color: '#1e40af', marginBottom: 16, display: 'flex', alignItems: 'center', gap: 8 }}>
          <Globe size={16} /> <strong>Web Scraper:</strong> {scrapeMessage}
        </div>
      )}

      {/* Category Filters */}
      <div style={{ display: 'flex', gap: 8, overflowX: 'auto', paddingBottom: 12, marginBottom: 20 }}>
        <button
          className={`btn ${category === '' && !directOnly ? 'btn-primary' : 'btn-secondary'}`}
          style={{ padding: '6px 14px', fontSize: '0.85rem' }}
          onClick={() => { setCategory(''); setDirectOnly(false); setIsEvaluated(false); }}
        >
          All Categories
        </button>
        <button
          className={`btn ${directOnly ? 'btn-primary' : 'btn-secondary'}`}
          style={{ padding: '6px 14px', fontSize: '0.85rem' }}
          onClick={() => { setDirectOnly(!directOnly); }}
        >
          <Zap size={13} /> Direct Apply (5)
        </button>
        {categories.map((cat) => (
          <button
            key={cat}
            className={`btn ${category === cat ? 'btn-primary' : 'btn-secondary'}`}
            style={{ padding: '6px 14px', fontSize: '0.85rem' }}
            onClick={() => { setCategory(cat); setIsEvaluated(false); }}
          >
            {cat}
          </button>
        ))}
      </div>

      {/* Scheme Cards Grid */}
      <div className="grid-2">
        {(isEvaluated && matchedResults.length > 0 ? matchedResults.map(r => ({ ...r.scheme, rule_eval: r.rule_evaluation })) : schemes)
          .filter(s => !directOnly || s.direct_apply)
          .map((s) => {
          const ruleEval = s.rule_eval;
          const isEligible = ruleEval?.overall_status === 'potentially_eligible';

          return (
            <div key={s.id} className="card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    <span className="badge badge-info">{s.category}</span>
                    {s.direct_apply && (
                      <span className="badge badge-matched"><Zap size={11} /> Direct Apply</span>
                    )}
                    {s.scrape_status === 'live_scraped' && (
                      <span className="badge badge-matched" title={`Scraped from ${s.scraped_from} at ${s.scraped_at}`}>
                        <Globe size={11} /> Live Scraped
                      </span>
                    )}
                  </div>
                  {ruleEval && (
                    isEligible ? (
                      <span className="badge badge-matched">✓ Potentially Eligible</span>
                    ) : (
                      <span className="badge badge-unknown">? Verification Needed</span>
                    )
                  )}
                </div>
                <h3 style={{ fontSize: '1.15rem', fontWeight: 700, color: 'var(--gray-900)', marginBottom: 8 }}>
                  {s.name}
                </h3>
                <p style={{ fontSize: '0.9rem', color: 'var(--gray-600)', marginBottom: 12 }}>
                  {s.simplified_description || s.description}
                </p>
              </div>

              <div style={{ borderTop: '1px solid var(--gray-200)', paddingTop: 12, marginTop: 12, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <a
                  href={s.apply_url || s.source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-primary"
                  style={{ padding: '6px 12px', fontSize: '0.82rem', textDecoration: 'none' }}
                >
                  Apply on Official Site <ExternalLink size={12} />
                </a>

                <div style={{ display: 'flex', gap: 8 }}>
                  {s.direct_apply && onDirectApply && (
                    <button className="btn btn-secondary" style={{ padding: '6px 12px', fontSize: '0.82rem' }} onClick={() => onDirectApply(s.id)}>
                      <Zap size={13} /> Pre-Fill & Track
                    </button>
                  )}
                  <button className="btn btn-secondary" style={{ padding: '6px 12px', fontSize: '0.82rem' }} onClick={() => onSelectScheme(s.id)}>
                    Details <ArrowRight size={14} />
                  </button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
