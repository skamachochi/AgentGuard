from ddgs import DDGS


def web_search(query: str, num_results: int = 5) -> str:
    """Search the web and return the top results for a given query."""
    try:
        results = DDGS().text(query, max_results=num_results)
    except Exception as e:
        return f"Error searching the web: {e}"
    return "\n".join(f"{r['title']}\n{r['href']}\n{r['body']}\n" for r in results)
