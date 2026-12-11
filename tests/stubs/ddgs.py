"""A stand-in for the `ddgs` web search package, put on the kernel's PYTHONPATH by tests/test_cookbook_pocketflow_v2.py: the recipes' `web_search` tool
imports it first, so no test makes a live search (slow, and the answer differs from run to run)."""


class DDGS:
    def text(self, query, max_results=5, **_):
        return [{"title": f"Result {i} for {query}", "href": f"https://example.com/{i}", "body": f"Canned text {i} about {query}."}
                for i in range(1, min(max_results, 2) + 1)]
