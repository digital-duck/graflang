"""Rust code generator (experimental). Cedar policies are not compiled: they are copied to resources/policies/, and the generated policies.rs denies until the official cedar-policy crate is wired in."""

from typing import Dict, Any
from pathlib import Path
from jinja2 import Environment, FileSystemLoader



class RustCodeGenerator:
    """Generates Rust code from GraphLang IR."""
    
    def __init__(
        self,
        graph_data: Dict,
        resources: Dict,
        analysis: Dict,
    ):
        self.graph_data = graph_data
        self.resources = resources
        self.analysis = analysis
        
        template_dir = Path(__file__).parent / "templates"
        self.env = Environment(loader=FileSystemLoader(template_dir))
    
    def generate(self) -> Dict[str, str]:
        """Generate all Rust files."""
        files = {
            'Cargo.toml': self._generate_cargo_toml(),
            'main.rs': self._generate_main(),
            'workflow.rs': self._generate_workflow(),
            'nodes.rs': self._generate_nodes(),
            'context.rs': self._generate_context(),
        }
        
        files['policies.rs'] = self._generate_policies()
        return files

    def _generate_policies(self) -> str:
        """policies.rs: every GUARD is denied (fail closed) until the official cedar-policy crate evaluates the policies copied to resources/policies/."""
        return "\n".join([
            "// Cedar policies are copied to resources/policies/ but not compiled (graflang has no Cedar-to-Rust compiler).",
            "// Until the official cedar-policy crate is wired in here, every GUARD denies.",
            "",
            "use crate::context::ExecutionContext;",
            "",
            "/// Evaluate policies for a specific GUARD node.",
            "pub fn evaluate_for_node(_node_id: &str, _ctx: &ExecutionContext) -> bool {",
            "    false",
            "}",
        ])

    def _generate_cargo_toml(self) -> str:
        template = self.env.get_template('Cargo.toml.j2')
        return template.render(
            name=self.graph_data['workflow']['name'],
            version="0.1.0",
        )
    
    def _generate_main(self) -> str:
        template = self.env.get_template('main.rs.j2')
        return template.render(
            workflow_name=self.graph_data['workflow']['name'],
        )
    
    def _generate_workflow(self) -> str:
        template = self.env.get_template('workflow.rs.j2')
        return template.render(
            workflow=self.graph_data['workflow'],
            nodes=self.graph_data['nodes'],
            edges=self.graph_data['edges'],
        )
    
    def _generate_nodes(self) -> str:
        template = self.env.get_template('nodes.rs.j2')
        return template.render(
            nodes=self.graph_data['nodes'],
            resources=self.resources,
        )
    
    def _generate_context(self) -> str:
        return '''// Execution context
use std::collections::HashMap;

pub struct ExecutionContext {
    pub data: HashMap<String, String>,
    pub principal: Entity,
    pub action: Entity,
    pub resource: Entity,
    pub context: HashMap<String, String>,
    pub proposed_delta: Option<GraphDelta>,
    pub mutation_count: usize,
    pub max_allowed_mutations: usize,
    pub human_approval: bool,
    pub contains_pii: bool,
}

pub struct Entity {
    pub id: String,
    pub parents: Vec<String>,
}

impl Entity {
    pub fn new(id: &str) -> Self {
        Self { id: id.to_string(), parents: Vec::new() }
    }
    
    pub fn is_in(&self, parent_id: &str) -> bool {
        self.id == parent_id || self.parents.contains(&parent_id.to_string())
    }
}

pub struct GraphDelta {
    pub action: String,
    pub node_type: Option<String>,
    pub source_port: Option<String>,
}

impl ExecutionContext {
    pub fn new() -> Self {
        Self {
            data: HashMap::new(),
            principal: Entity::new("llm-agent"),
            action: Entity::new("unknown"),
            resource: Entity::new("execution_topology"),
            context: HashMap::new(),
            proposed_delta: None,
            mutation_count: 0,
            max_allowed_mutations: 10,
            human_approval: false,
            contains_pii: false,
        }
    }
    
    pub fn set(&mut self, key: &str, value: String) {
        self.data.insert(key.to_string(), value);
    }
    
    pub fn get(&self, key: &str) -> Option<&String> {
        self.data.get(key)
    }
}
'''
