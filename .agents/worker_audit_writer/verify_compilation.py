import os
import py_compile
import sys

def main():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    categories = {
        'root': [],
        'boost_it': [],
        'tests': [],
        'other': []
    }

    for root, dirs, files in os.walk(repo_root):
        # Skip .git, .agents, __pycache__, .pytest_cache, build, dist, venv
        parts = os.path.relpath(root, repo_root).split(os.sep)
        if any(p in ('.git', '.agents', '__pycache__', '.pytest_cache', 'build', 'dist', '.venv') for p in parts):
            continue
        for f in files:
            if f.endswith('.py'):
                full_path = os.path.join(root, f)
                rel_path = os.path.relpath(full_path, repo_root)
                if rel_path.startswith('boost_it' + os.sep):
                    categories['boost_it'].append(rel_path)
                elif rel_path.startswith('tests' + os.sep):
                    categories['tests'].append(rel_path)
                elif os.sep not in rel_path:
                    categories['root'].append(rel_path)
                else:
                    categories['other'].append(rel_path)

    total_count = sum(len(v) for v in categories.values())
    print(f"Total Python files found: {total_count}")
    print(f"  Root files: {len(categories['root'])}")
    print(f"  boost_it package files: {len(categories['boost_it'])}")
    print(f"  tests files: {len(categories['tests'])}")
    print(f"  other files: {len(categories['other'])}")

    results = {'pass': [], 'fail': []}
    detailed_results = {}

    for cat in ['root', 'boost_it', 'tests', 'other']:
        file_list = categories[cat]
        detailed_results[cat] = {'pass': [], 'fail': []}
        for rel in sorted(file_list):
            full = os.path.join(repo_root, rel)
            try:
                py_compile.compile(full, doraise=True)
                results['pass'].append(rel)
                detailed_results[cat]['pass'].append(rel)
            except py_compile.PyCompileError as e:
                results['fail'].append((rel, str(e)))
                detailed_results[cat]['fail'].append((rel, str(e)))
                print(f"FAIL: {rel} -> {e}")

    print("\n=== COMPILATION SUMMARY ===")
    print(f"Passed: {len(results['pass'])} / {total_count}")
    print(f"Failed: {len(results['fail'])} / {total_count}")
    
    for cat in ['root', 'boost_it', 'tests', 'other']:
        print(f"Category '{cat}': {len(detailed_results[cat]['pass'])} passed, {len(detailed_results[cat]['fail'])} failed")
        
    if results['fail']:
        print("\nFailures:")
        for f, err in results['fail']:
            print(f"  - {f}: {err}")
    else:
        print("\nSUCCESS: All files compiled successfully with zero syntax errors!")

if __name__ == "__main__":
    main()
