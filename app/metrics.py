"""
Metrics tracking for jobs, matches, and latency.
"""
import time
from typing import Dict, List
from collections import defaultdict
from datetime import datetime, timedelta
from prometheus_client import Counter, Histogram, Gauge
import threading

# Prometheus metrics
jobs_total = Counter('jobs_processed_total', 'Total number of jobs processed', ['status'])
matches_total = Counter('matches_total', 'Total number of matches', ['strategy', 'matched'])
job_latency = Histogram('job_latency_seconds', 'Job processing latency in seconds', ['status'])
active_jobs = Gauge('active_jobs', 'Number of currently active jobs')

# In-memory metrics (for simple log-based approach)
_metrics_lock = threading.Lock()
_metrics = {
    'jobs_processed': 0,
    'jobs_by_status': defaultdict(int),
    'matches_total': 0,
    'matches_by_strategy': defaultdict(int),
    'unmatched_lines': 0,
    'job_latencies': [],  # Store latencies for percentile calculation
    'match_rate': 0.0,
}


def record_job_started():
    """Record that a job has started."""
    with _metrics_lock:
        active_jobs.inc()
        _metrics['jobs_processed'] += 1


def record_job_completed(status: str, latency_seconds: float):
    """Record that a job has completed."""
    with _metrics_lock:
        active_jobs.dec()
        jobs_total.labels(status=status).inc()
        job_latency.labels(status=status).observe(latency_seconds)
        
        _metrics['jobs_by_status'][status] += 1
        _metrics['job_latencies'].append(latency_seconds)
        
        # Keep only last 1000 latencies for percentile calculation
        if len(_metrics['job_latencies']) > 1000:
            _metrics['job_latencies'] = _metrics['job_latencies'][-1000:]


def record_match(strategy: str, matched: bool = True):
    """Record a match event."""
    with _metrics_lock:
        matches_total.labels(strategy=strategy, matched='true' if matched else 'false').inc()
        
        if matched:
            _metrics['matches_total'] += 1
            _metrics['matches_by_strategy'][strategy] += 1
        else:
            _metrics['unmatched_lines'] += 1


def calculate_match_rate(matches: int, unmatched: int) -> float:
    """Calculate overall match rate."""
    total_lines = matches + unmatched
    if total_lines == 0:
        return 0.0
    return matches / total_lines


def calculate_percentiles(latencies: List[float]) -> Dict[str, float]:
    """Calculate p50, p95, p99 percentiles from latency list."""
    if not latencies:
        return {'p50': 0.0, 'p95': 0.0, 'p99': 0.0}
    
    sorted_latencies = sorted(latencies)
    n = len(sorted_latencies)
    
    # Handle edge cases for small lists
    p50_idx = int(n * 0.50) if n > 0 else 0
    p95_idx = int(n * 0.95) if n > 1 else (n - 1 if n > 0 else 0)
    p99_idx = int(n * 0.99) if n > 1 else (n - 1 if n > 0 else 0)
    
    return {
        'p50': sorted_latencies[p50_idx] if p50_idx < n else 0.0,
        'p95': sorted_latencies[p95_idx] if p95_idx < n else 0.0,
        'p99': sorted_latencies[p99_idx] if p99_idx < n else 0.0,
    }


def get_metrics_summary() -> Dict:
    """Get a summary of all metrics."""
    try:
        # Acquire lock and copy data quickly
        with _metrics_lock:
            latencies = list(_metrics['job_latencies'])  # Create a copy
            jobs_processed = _metrics['jobs_processed']
            jobs_by_status = dict(_metrics['jobs_by_status'])
            matches_total = _metrics['matches_total']
            unmatched_lines = _metrics['unmatched_lines']
            matches_by_strategy = dict(_metrics['matches_by_strategy'])
        
        # Calculate outside the lock to avoid blocking
        match_rate = calculate_match_rate(matches_total, unmatched_lines)
        percentiles = calculate_percentiles(latencies)
        
        return {
            'jobs_processed_total': jobs_processed,
            'jobs_by_status': jobs_by_status,
            'matches_total': matches_total,
            'unmatched_lines': unmatched_lines,
            'match_rate': round(match_rate, 4),
            'matches_by_strategy': matches_by_strategy,
            'job_latency': {
                'p50_ms': round(percentiles['p50'] * 1000, 2),
                'p95_ms': round(percentiles['p95'] * 1000, 2),
                'p99_ms': round(percentiles['p99'] * 1000, 2),
                'count': len(latencies),
            }
        }
    except Exception as e:
        # Return empty metrics if there's an error
        return {
            'jobs_processed_total': 0,
            'jobs_by_status': {},
            'matches_total': 0,
            'unmatched_lines': 0,
            'match_rate': 0.0,
            'matches_by_strategy': {},
            'job_latency': {
                'p50_ms': 0.0,
                'p95_ms': 0.0,
                'p99_ms': 0.0,
                'count': 0,
            },
            'error': str(e)
        }

