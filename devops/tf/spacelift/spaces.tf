resource "spacelift_space" "prod" {
  name            = "prod"
  description     = "Production infrastructure stacks."
  parent_space_id = "root"
}

resource "spacelift_space" "dev" {
  name            = "dev"
  description     = "Development and sandbox stacks."
  parent_space_id = "root"
}