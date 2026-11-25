## Concept: Recursion, Binary Search Trees & Multi-Key Sorting

Tree-shaped structures—such as nested service dependencies, JSON ASTs, and ordered search indexes—map naturally to recursion.

### Recursive Traversal & Binary Search Trees (BST)
In a **Binary Search Tree**, every node's left subtree holds strictly smaller keys, and its right subtree holds strictly larger keys:
* **Insert:** Recurse left if `key < node.key`, right if `key > node.key`, or update/skip if equal.
* **In-order traversal (`left -> node -> right`):** Yields all keys in **sorted ascending order**.

```python
def sum_directory_bytes(node: dict[str, object]) -> int:
    total = int(node.get("bytes", 0))
    for child in node.get("children", []):
        total += sum_directory_bytes(child)
    return total
```

### Multi-Key Custom Sorting & Pre-Scaffolded `@dataclass` Nodes
* Sort complex objects cleanly by returning a tuple from `key=`, e.g., `key=lambda item: (-item["priority"], item["name"])`.
* The starter provides `BSTNode` using `@dataclass(slots=True)` and `"BSTNode | None"` string annotations (forward references allow a class to type-hint references to itself before Python finishes defining the class; Module 3 dives deeper into dataclasses).
* When walking dependency graphs that may contain cycles, maintain a `visited: set[str]` so each node is visited at most once:
```python
def collect_reachable(graph: dict[str, list[str]], start: str) -> set[str]:
    visited: set[str] = set()
    def visit(node: str) -> None:
        for nxt in graph.get(node, ()):
            if nxt not in visited:
                visited.add(nxt)
                visit(nxt)
    visit(start)
    return visited
```

### Challenge
Implement `collect_transitive_deps`, `MetricBST` (`insert`, `contains`, `inorder`), and `sort_services` in `tree_and_sort.py`.
