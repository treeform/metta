variable "region" {
  type    = string
  default = "us-east-1"
}

variable "account_ids" {
  type = map(string)
  default = {
    softmax    = "751442549699"
    tournament = "583928386201"
    sandbox    = "015142856185"
  }
}
