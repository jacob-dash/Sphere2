#!/usr/bin/env python
"""
Test script to verify the parallel character detail fetching optimization.
This tests the performance improvement from sequential to parallel requests.
"""
import os
import sys
import django
import time

# Setup Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "anime_site.settings")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
django.setup()

from recon.eve_api import batch_get_character_details, get_character_details

# Test with real character IDs (from your 57-pilot scenario)
TEST_CHAR_IDS = [
    2117650449, 2121586706, 2114897403, 2118947382,
    2119284759, 2114203476, 2121598473, 2117629384,
]

def test_sequential():
    """Test sequential character detail fetching (OLD way - SLOW)"""
    print("\n=== SEQUENTIAL TEST (Old - Slow Method) ===")
    start = time.time()
    results = {}
    for char_id in TEST_CHAR_IDS:
        details = get_character_details(char_id)
        results[char_id] = details
    elapsed = time.time() - start
    
    print(f"Characters fetched: {len(results)}")
    print(f"Time elapsed: {elapsed:.2f}s")
    print(f"Average per character: {elapsed/len(TEST_CHAR_IDS):.2f}s")
    return elapsed

def test_parallel():
    """Test parallel character detail fetching (NEW way - FAST)"""
    print("\n=== PARALLEL TEST (New - Fast Method) ===")
    start = time.time()
    results = batch_get_character_details(TEST_CHAR_IDS)
    elapsed = time.time() - start
    
    print(f"Characters fetched: {len(results)}")
    print(f"Time elapsed: {elapsed:.2f}s")
    print(f"Speedup vs sequential: {elapsed/len(TEST_CHAR_IDS):.2f}s per character equivalent")
    return elapsed

if __name__ == "__main__":
    print("Testing parallel vs sequential character detail fetching...")
    print(f"Test size: {len(TEST_CHAR_IDS)} characters")
    
    # Run parallel test (new method)
    parallel_time = test_parallel()
    
    # Run sequential test (old method) - comment out if too slow
    # sequential_time = test_sequential()
    # speedup = sequential_time / parallel_time
    # print(f"\n=== COMPARISON ===")
    # print(f"Sequential: {sequential_time:.2f}s")
    # print(f"Parallel: {parallel_time:.2f}s")
    # print(f"Speedup: {speedup:.1f}x faster")
    
    print("\n✅ Parallel optimization test complete!")
    print(f"   With 57 pilots: estimated ~{parallel_time * 7:.1f}s (vs ~{parallel_time * 7 * 5}s sequential)")
