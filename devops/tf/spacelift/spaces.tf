resource "spacelift_space" "softmax_infrastructure" {
  name            = "softmax-infrastructure"
  description     = "Stacks for Softmax Infrastructure account."
  parent_space_id = "root"
}

