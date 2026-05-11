data "spacelift_spaces" "all" {}

locals {
  spacelift_aws_id  = "324880187172"
  spacelift_account = "Metta-AI"

  space_by_name = { for s in data.spacelift_spaces.all.spaces : s.name => s.space_id }

  accounts = {
    infrastructure = { id = "751442549699", name = "SoftMax Infrastructure", email = "daveey+smi@softmax.com", space = "prod" }
    tournament     = { id = "583928386201", name = "Softmax Tournament", email = "nishad@softmax.com", space = "prod" }
    sandbox        = { id = "015142856185", name = "Softmax Sandbox", email = "nishad+sandbox@softmax.com", space = "dev" }
    staging        = { id = "879816410702", name = "Softmax Staging", email = "slava+staging@softmax.com", space = "dev" }
    artifacts      = { id = "471879937681", name = "artifacts", email = "nishad+artifacts@softamx.com", space = "prod" }
  }

  account_provider_instances = local.accounts

}
