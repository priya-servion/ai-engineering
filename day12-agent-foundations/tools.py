"""The two tools, with a log line every time one of them really runs."""
import json

from document_search import search_documents
from requirements_parser import parse_requirements

TOOL_LOG = []

FUNCTIONS = {
    "parse_requirements": parse_requirements,
    "search_documents": search_documents,
}


def run_tool(name, args):
    TOOL_LOG.append(f"{name}({json.dumps(args)})")
    print(f"   [tool ran] {name} {args}")
    if name not in FUNCTIONS:
        return {"error": f"Unknown tool {name}"}
    try:
        return FUNCTIONS[name](**args)
    except Exception as e:  # give the error back to the model instead of crashing the loop
        return {"error": str(e)}
