resource "spacelift_space" "softmax_infrastructure" {
  name            = "softmax-infrastructure"
  description     = "Stacks for Softmax Infrastructure account."
  parent_space_id = "root"
}

import {
  to = spacelift_space.softmax_infrastructure
  id = "softmax-infrastructure-01KR79K7R1VSSH8820FWWJ6F38"
}
