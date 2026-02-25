"""
main.py
-------
Entry point for the AI Voice Interview Engine.

Usage:
    python main.py
    python main.py --session-id my_candidate_001
    python main.py --list-sessions
"""

import argparse
import sys
from modules.session_manager import SessionManager
from modules.ask_question    import QUESTIONS
from modules.storage         import list_sessions, load_session_metadata


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AI Voice Interview Engine — Backend CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                            # Start a new interview
  python main.py --session-id candidate_01  # Use a fixed session ID
  python main.py --list-sessions            # List all past sessions
        """,
    )
    parser.add_argument(
        "--session-id",
        type=str,
        default=None,
        help="Custom session ID (auto-generated UUID if not provided)",
    )
    parser.add_argument(
        "--list-sessions",
        action="store_true",
        help="List all recorded sessions and exit",
    )
    parser.add_argument(
        "--max-secs",
        type=float,
        default=30.0,
        help="Maximum recording time per answer in seconds (default: 30)",
    )
    parser.add_argument(
        "--silence",
        type=float,
        default=3.0,
        help="Seconds of silence to auto-stop recording (default: 3.0)",
    )
    parser.add_argument(
        "--initial-silence",
        type=float,
        default=10.0,
        help="Seconds of initial silence allowed before skipping (default: 10.0)",
    )
    parser.add_argument(
        "--language",
        type=str,
        default="en-US",
        help="BCP-47 language code for speech recognition (default: en-US)",
    )
    return parser.parse_args()


def cmd_list_sessions() -> None:
    sessions = list_sessions()
    if not sessions:
        print("No sessions found.")
        return
    print(f"\n{'Session ID':<40}  {'Status':<12}  Answers")
    print("─" * 70)
    for sid in sessions:
        meta = load_session_metadata(sid)
        if meta:
            print(f"{sid:<40}  {meta.get('status','?'):<12}  {len(meta.get('answers',[]))}")
        else:
            print(f"{sid:<40}  (no metadata)")
    print()


def main() -> None:
    args = parse_args()

    if args.list_sessions:
        cmd_list_sessions()
        sys.exit(0)

    manager = SessionManager(
        questions=QUESTIONS,
        session_id=args.session_id,
        max_answer_secs=args.max_secs,
        silence_limit=args.silence,
        initial_silence_limit=args.initial_silence,
        language=args.language,
    )

    try:
        manager.run()
    except KeyboardInterrupt:
        print("\n\n[Main] Interview interrupted by user.")
        manager.storage.finalise("interrupted")
        print(f"[Main] Partial session saved: sessions/{manager.session_id}/")
        sys.exit(0)


if __name__ == "__main__":
    main()
