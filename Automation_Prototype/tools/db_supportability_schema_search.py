import os
"""
Read-only schema search for Supportability Dashboard tables/views.

Connects to the annotet-dev PostgreSQL DB and runs ONLY SELECT queries against
information_schema to find tables, views, and columns whose names match any of
the supportability-dashboard keywords. Then returns:

  1. List of matching tables/views
  2. Relevant columns in each
  3. Row counts
  4. Sample 5 rows from the most likely table
  5. A recommendation on which table powers the dashboard

NO writes. NO DDL. Read-only only.
"""
import sys
import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
load_dotenv()

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CFG = dict(
    host=os.getenv("DB_HOST", ""),
    port=5432,
    dbname=os.getenv("DB_NAME", "data-ingestion"),
    user=os.getenv("DB_USER", ""),
    password=os.getenv("DB_PASSWORD", ""),
    sslmode="require",
    connect_timeout=15,
)

# Keywords the user asked us to look for
NAME_KEYWORDS = [
    "supportability", "eos", "eol", "end_of_support", "end_of_life",
    "lifecycle", "asset", "hostname", "os_name", "os_version",
    "hardware", "location", "bucket",
]


def fetch(cur, sql, params=None):
    cur.execute(sql, params or ())
    return cur.fetchall()


def main():
    print("Connecting to annotet-dev PostgreSQL (read-only)...")
    conn = psycopg2.connect(**CFG)
    conn.set_session(readonly=True, autocommit=True)  # belt-and-suspenders read-only
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    # --- 1. tables/views with any keyword in the NAME ---
    like_clauses = " OR ".join([f"LOWER(table_name) LIKE '%%{kw}%%'" for kw in NAME_KEYWORDS])
    sql_tables = f"""
        SELECT table_schema, table_name, table_type
        FROM information_schema.tables
        WHERE table_schema NOT IN ('information_schema', 'pg_catalog')
          AND ({like_clauses})
        ORDER BY table_schema, table_name
    """
    matched_by_name = fetch(cur, sql_tables)

    # --- 2. columns matching any keyword (catches tables whose NAME doesn't match) ---
    col_like = " OR ".join([f"LOWER(column_name) LIKE '%%{kw}%%'" for kw in NAME_KEYWORDS])
    sql_cols = f"""
        SELECT table_schema, table_name, column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_schema NOT IN ('information_schema', 'pg_catalog')
          AND ({col_like})
        ORDER BY table_schema, table_name, ordinal_position
    """
    matched_cols = fetch(cur, sql_cols)

    # Aggregate: every table that either matched by name OR has a matching column
    candidates = {}
    for r in matched_by_name:
        key = (r["table_schema"], r["table_name"], r["table_type"])
        candidates.setdefault(key, {"matched_columns": [], "name_match": True})
    for r in matched_cols:
        key = (r["table_schema"], r["table_name"], None)
        # Resolve type if we haven't seen this table yet
        found_key = None
        for k in candidates.keys():
            if k[0] == r["table_schema"] and k[1] == r["table_name"]:
                found_key = k
                break
        if found_key is None:
            type_row = fetch(cur,
                "SELECT table_type FROM information_schema.tables "
                "WHERE table_schema = %s AND table_name = %s",
                (r["table_schema"], r["table_name"]))
            tbl_type = type_row[0]["table_type"] if type_row else "?"
            new_key = (r["table_schema"], r["table_name"], tbl_type)
            candidates[new_key] = {"matched_columns": [], "name_match": False}
            found_key = new_key
        candidates[found_key]["matched_columns"].append(
            f'{r["column_name"]} ({r["data_type"]})'
        )

    print()
    print("=" * 78)
    print(f" 1) MATCHING TABLES / VIEWS  —  {len(candidates)} candidate(s)")
    print("=" * 78)
    rows = []
    for (schema, name, ttype), meta in sorted(candidates.items()):
        rows.append({
            "schema": schema, "table_name": name, "type": ttype or "?",
            "name_match": meta["name_match"],
            "matched_columns": meta["matched_columns"],
        })
        print(f"\n  {schema}.{name}   [{ttype}]   name-match={meta['name_match']}")
        if meta["matched_columns"]:
            for c in meta["matched_columns"]:
                print(f"     col: {c}")

    # --- 3. Row counts for each candidate ---
    print()
    print("=" * 78)
    print(" 2) ROW COUNTS")
    print("=" * 78)
    counted = []
    for r in rows:
        fq = f'"{r["schema"]}"."{r["table_name"]}"'
        try:
            res = fetch(cur, f"SELECT COUNT(*) AS n FROM {fq}")
            n = res[0]["n"]
            r["row_count"] = n
            counted.append(r)
            print(f"  {fq:65s}  {n:>10,} rows")
        except Exception as e:
            r["row_count"] = None
            print(f"  {fq:65s}  count failed: {type(e).__name__}: {e}")

    # --- 4. Full column listing for top candidates (by name-match + row count) ---
    print()
    print("=" * 78)
    print(" 3) FULL COLUMN LIST  —  top 5 candidates by relevance")
    print("=" * 78)
    counted.sort(key=lambda x: (not x["name_match"], -(x["row_count"] or 0)))
    top = counted[:5]
    for r in top:
        fq = f'{r["schema"]}.{r["table_name"]}'
        print(f"\n  Columns of {fq}  ({r['type']}, {r['row_count']:,} rows):")
        cols = fetch(cur, """
            SELECT column_name, data_type, is_nullable
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s
            ORDER BY ordinal_position
        """, (r["schema"], r["table_name"]))
        for c in cols:
            null = "NULL" if c["is_nullable"] == "YES" else "NOT NULL"
            print(f"     {c['column_name']:35s}  {c['data_type']:25s}  {null}")

    # --- 5. Sample 5 rows from the single most relevant candidate ---
    print()
    print("=" * 78)
    print(" 4) SAMPLE 5 ROWS  —  most likely supportability table")
    print("=" * 78)
    if top:
        best = top[0]
        fq = f'"{best["schema"]}"."{best["table_name"]}"'
        try:
            sample = fetch(cur, f"SELECT * FROM {fq} LIMIT 5")
            if sample:
                cols = list(sample[0].keys())
                print(f"\n  From {best['schema']}.{best['table_name']}:")
                print(f"  Columns: {cols}\n")
                for i, row in enumerate(sample, 1):
                    print(f"  Row {i}:")
                    for k in cols:
                        v = str(row[k])
                        if len(v) > 110:
                            v = v[:107] + "..."
                        print(f"     {k}: {v}")
                    print()
            else:
                print(f"  {fq} is empty.")
        except Exception as e:
            print(f"  Sample query failed: {type(e).__name__}: {e}")

    # --- 6. Recommendation ---
    print()
    print("=" * 78)
    print(" 5) RECOMMENDATION")
    print("=" * 78)
    if top:
        best = top[0]
        print(f"\n  Most likely table: {best['schema']}.{best['table_name']}")
        print(f"     type: {best['type']}, rows: {best['row_count']:,}")
        print(f"     name_match: {best['name_match']}")
        print(f"     keyword cols: {len(best['matched_columns'])}")
        print()
        print("  Reasons it stands out from the others:")
        if best["name_match"]:
            print("     - table name itself contains a supportability keyword")
        if best["matched_columns"]:
            print(f"     - has {len(best['matched_columns'])} columns matching the keyword list")
        if best["row_count"]:
            print(f"     - contains {best['row_count']:,} rows of data (not empty)")
        if len(top) > 1:
            print(f"\n  Other strong candidates (in order):")
            for r in top[1:]:
                print(f"     - {r['schema']}.{r['table_name']}  ({r['row_count']:,} rows, {len(r['matched_columns'])} keyword cols)")
    else:
        print("\n  No matching tables found. The supportability dashboard data may be:")
        print("     - keyed under terms we didn't search for")
        print("     - assembled from joins across multiple non-matching tables")
        print("     - sourced from outside the annotet-dev DB (mcp-client, ServiceNow, etc.)")

    cur.close()
    conn.close()
    print("\nDone. Connection closed.")


if __name__ == "__main__":
    main()
