from ddgs import DDGS
from llama_index.core.tools import FunctionTool


def web_search(query: str, num_results: int = 5) -> str:
    """Search the web and return the top results for a given query."""
    results = DDGS().text(query, max_results=num_results)
    return "\n".join(
        f"{r['title']}\n{r['href']}\n{r['body']}\n"
        for r in results
    )


web_search_tool = FunctionTool.from_defaults(fn=web_search)
