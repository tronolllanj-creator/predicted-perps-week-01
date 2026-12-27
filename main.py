# -*- coding: utf-8 -*-
import os
import sys
import shutil

def main():
    # Resolve base directory from __file__
    base_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Locate PREDICTED.json beside itself or in /bot/PREDICTED.json
    candidates = [
        os.path.join(base_dir, "PREDICTED.json"),
        "/bot/PREDICTED.json"
    ]
    
    source_path = None
    for c in candidates:
        if os.path.exists(c):
            source_path = c
            break
            
    if not source_path:
        print("ERROR: PREDICTED.json not found", file=sys.stderr)
        sys.exit(1)
        
    # Determine output directory from env MAKEFUN_OUTPUT_DIR or /output
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(output_dir, exist_ok=True)
    except Exception as e:
        print(f"ERROR: Could not create output directory {output_dir}: {e}", file=sys.stderr)
        sys.exit(1)
        
    dest_path = os.path.join(output_dir, "PREDICTED.json")
    
    try:
        shutil.copyfile(source_path, dest_path)
    except Exception as e:
        print(f"ERROR: Could not copy PREDICTED.json: {e}", file=sys.stderr)
        sys.exit(1)
        
    print(f"Successfully copied {source_path} to {dest_path}")

if __name__ == "__main__":
    main()
