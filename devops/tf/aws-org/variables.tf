locals {
  spacelift_aws_id  = "324880187172"
  spacelift_account = "Metta-AI"

  accounts = {
    infrastructure = { id = "751442549699", name = "SoftMax Infrastructure", email = "daveey+smi@softmax.com" }
    tournament     = { id = "583928386201", name = "Softmax Tournament", email = "nishad@softmax.com" }
    sandbox        = { id = "015142856185", name = "Softmax Sandbox", email = "nishad+sandbox@softmax.com" }
    staging        = { id = "879816410702", name = "Softmax Staging", email = "slava+staging@softmax.com" }
    artifacts      = { id = "471879937681", name = "artifacts", email = "nishad+artifacts@softamx.com" }
  }

  account_provider_instances = local.accounts

}
