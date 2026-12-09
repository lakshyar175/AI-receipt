import argparse
from indexer.engine import RepoIndexEngine


def main():
    parser = argparse.ArgumentParser(description="AI-Ready Repository Indexer")
    parser.add_argument("command", choices=["index", "map", "search"])
    parser.add_argument("--repo", default=".", help="Path to target repository")
    parser.add_argument("--query", default="", help="Search query for AI context")
    parser.add_argument("--top-k", type=int, default=5, help="Number of results")
    args = parser.parse_args()

    engine = RepoIndexEngine(args.repo)

    if args.command == "index":
        res = engine.build_or_update()
        print("Index complete:", res["stats"])
        print(
            f"Total files: {res['index']['total_files']}, "
            f"Total chunks: {res['index']['total_chunks']}"
        )

    elif args.command == "map":
        print(engine.get_repo_map())

    elif args.command == "search":
        if not args.query:
            print("Provide --query '...' to search.")
            return
        results = engine.search(args.query, top_k=args.top_k)
        for rank, item in enumerate(results, 1):
            print(
                f"\n[{rank}] {item['file_path']}:{item['start_line']}-{item['end_line']} "
                f"({item['symbol']}) | score={item['score']}"
            )
            print("-" * 60)
            print("\n".join(item["code"].splitlines()[:12]))


if __name__ == "__main__":
    main()