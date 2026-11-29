"""Vẽ workflow LangGraph hiện tại và xuất ra file PNG.

Chạy từ thư mục gốc của project:

    python -m app.agents.test
    python -m app.agents.test --output workflow_graph.png
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from app.agents.base.graph import create_workflow


async def export_graph(output_path: Path) -> Path:
    """Compile workflow và render sơ đồ bằng Mermaid thành PNG."""
    workflow = await create_workflow()
    graph = workflow.get_graph()

    output_path = output_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    graph.draw_mermaid_png(output_file_path=str(output_path))

    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Vẽ workflow của agent và xuất thành ảnh PNG."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("workflow_graph.png"),
        help="Đường dẫn file PNG đầu ra (mặc định: workflow_graph.png).",
    )
    args = parser.parse_args()

    output_path = asyncio.run(export_graph(args.output))
    print(f"Đã xuất graph: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
