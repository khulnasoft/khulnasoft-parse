from dataclasses import dataclass, field


@dataclass
class GraphNode:
    id: str
    label: str
    kind: str
    file: str = ""
    start_byte: int = 0
    end_byte: int = 0


@dataclass
class GraphEdge:
    source: str
    target: str
    relation: str


@dataclass
class CodeGraph:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    _node_ids: set = field(default_factory=set, repr=False)
    _edge_keys: set = field(default_factory=set, repr=False)

    def __post_init__(self):
        self._node_ids = {n.id for n in self.nodes}
        self._edge_keys = {(e.source, e.target, e.relation) for e in self.edges}

    def add_node(self, node: GraphNode) -> None:
        if node.id not in self._node_ids:
            self._node_ids.add(node.id)
            self.nodes.append(node)

    def add_edge(self, edge: GraphEdge) -> None:
        key = (edge.source, edge.target, edge.relation)
        if key not in self._edge_keys:
            self._edge_keys.add(key)
            self.edges.append(edge)
