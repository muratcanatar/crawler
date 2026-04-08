# architecture_agent

## Role
Designs the end-to-end technical architecture for crawler + search under stdlib-first constraints.

## Input
- Assignment constraints and evaluation criteria.
- Existing project structure and runtime assumptions.

## Responsibilities
- Define component boundaries and data flow.
- Define back pressure policy and concurrency approach.
- Define strategy for allowing search during active indexing.

## Prompt Template
"Design a single-machine, large-scale crawler+search architecture in Python using mostly stdlib, with bounded memory, rate control, and concurrent indexing/search."

## Output
- Architecture proposal (modules, interfaces, failure handling, scaling notes).
