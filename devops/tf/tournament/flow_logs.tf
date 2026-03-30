data "aws_iam_policy_document" "vpc_flow_logs_assume_role" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["vpc-flow-logs.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "vpc_flow_logs" {
  name               = "${var.cluster_name}-vpc-flow-logs"
  assume_role_policy = data.aws_iam_policy_document.vpc_flow_logs_assume_role.json

  tags = merge(local.tags, { Name = "${var.cluster_name}-vpc-flow-logs" })
}

data "aws_iam_policy_document" "vpc_flow_logs_write" {
  statement {
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["${aws_cloudwatch_log_group.vpc_flow_logs.arn}:*"]
  }

  statement {
    actions = [
      "logs:DescribeLogGroups",
      "logs:DescribeLogStreams",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "vpc_flow_logs" {
  name   = "VPCFlowLogsWrite"
  role   = aws_iam_role.vpc_flow_logs.id
  policy = data.aws_iam_policy_document.vpc_flow_logs_write.json
}

resource "aws_cloudwatch_log_group" "vpc_flow_logs" {
  name              = "/aws/vpc-flow-log/${var.cluster_name}"
  retention_in_days = var.vpc_flow_log_retention_days

  tags = merge(local.tags, { Name = "${var.cluster_name}-vpc-flow-logs" })
}

resource "aws_flow_log" "vpc" {
  iam_role_arn             = aws_iam_role.vpc_flow_logs.arn
  log_destination          = aws_cloudwatch_log_group.vpc_flow_logs.arn
  log_destination_type     = "cloud-watch-logs"
  max_aggregation_interval = 60
  traffic_type             = "ALL"
  vpc_id                   = module.vpc.vpc_id

  tags = merge(local.tags, { Name = "${var.cluster_name}-vpc-flow-log" })

  depends_on = [aws_iam_role_policy.vpc_flow_logs]
}

output "vpc_flow_log_id" {
  value       = aws_flow_log.vpc.id
  description = "ID of the Tournament VPC Flow Log."
}

output "vpc_flow_log_group_name" {
  value       = aws_cloudwatch_log_group.vpc_flow_logs.name
  description = "CloudWatch Log Group for Tournament VPC Flow Logs."
}
