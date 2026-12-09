import argparse
from indexer.engine import AutoRepoIndexer


def main() -> None:
    parser = argparse.ArgumentParser(description="Automatic AI-Ready Repository Indexer")
    parser.add_argument(
        "command",
        choices=["index", "map", "search", "context"],
        help="Action to run",
    )
    parser.add_argument("--repo", default=".", help="Path to target repository")
    parser.add_argument("--query", default="", help="Search query or prompt")
    parser.add_argument("--top-k", type=int, default=5, help="Number of results")
    parser.add_argument(
        "--max-chars", type=int, default=3000, help="Max characters for context output"
    )
    args = parser.parse_args()

    auto = AutoRepoIndexer(args.repo, min_sync_interval=0.0)

    if args.command == "index":
        res = auto.sync(force=True)
        print("Index complete:", res["stats"])
        print(
            f"Total files: {res['index']['total_files']}, "
            f"Total chunks: {res['index']['total_chunks']}"
        )

    elif args.command == "map":
        print(auto.engine.get_repo_map())

    elif args.command == "search":
        if not args.query:
            print("Provide --query '...' to search.")
            return
        results = auto.search(args.query, top_k=args.top_k)
        for rank, item in enumerate(results, 1):
            print(
                f"\n[{rank}] {item['file_path']}:{item['start_line']}-{item['end_line']} "
                f"({item['symbol']}) | score={item['score']}"
            )
            print("-" * 60)
            print("\n".join(item["code"].splitlines()[:12]))

    elif args.command == "context":
        if not args.query:
            print("Provide --query '...' to build prompt context.")
            return
        print(
            auto.context_for_prompt(
                args.query, top_k=args.top_k, max_chars=args.max_chars
            )
        )


if __name__ == "__main__":
    main()