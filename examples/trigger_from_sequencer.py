#!/usr/bin/env python3
"""Example showing how sans_sequencer triggers SANSAutoReducer and gets notified.

Usage:
    # 1. Start the GUI app in one terminal:
    python3 run_app.py

    # 2. Trigger a reduction from your instrument sequencer (or this script):
    python3 examples/trigger_from_sequencer.py --run 100464 --can 100463 --strategy mock_1d
"""

from __future__ import annotations

import argparse
import threading

from sans_auto_reducer.ipc.client import CallbackListener, ReducerClient


def main() -> None:
    parser = argparse.ArgumentParser(description="Trigger a reduction on SANSAutoReducer.")
    parser.add_argument("--url", default="http://127.0.0.1:8765", help="SANSAutoReducer server URL.")
    parser.add_argument("--run", default="100464", help="Sample run number or file path.")
    parser.add_argument("--can", default="100463", help="Can / background run number.")
    parser.add_argument(
        "--strategy",
        default=None,
        help="Optional strategy override (e.g. standard_1d, 2d_q, wavelength_overlap, anisotropic_sectors, mock_1d).",
    )
    parser.add_argument(
        "--async-callback",
        action="store_true",
        help="Demonstrate asynchronous triggering with a completion webhook callback.",
    )
    args = parser.parse_args()

    client = ReducerClient(args.url)
    print("Server health:", client.health())

    if not args.async_callback:
        # Synchronous mode: blocks until reduction completes and returns saved file paths
        print(f"Triggering synchronous reduction for run {args.run}...")
        result = client.trigger_reduction(
            sample_run=args.run,
            can_run=args.can,
            strategy=args.strategy,
            wait=True,
        )
        print("Reduction complete:", result)
    else:
        # Asynchronous mode: receives a push notification via CallbackListener when done
        done = threading.Event()

        def on_complete(payload: dict) -> None:
            print("Received completion notification:", payload)
            done.set()

        listener = CallbackListener(on_complete)
        callback_url = listener.start()
        try:
            queued = client.trigger_reduction(
                sample_run=args.run,
                can_run=args.can,
                strategy=args.strategy,
                callback_url=callback_url,
                wait=False,
            )
            print("Queued job:", queued)
            done.wait(timeout=120)
        finally:
            listener.stop()


if __name__ == "__main__":
    main()
