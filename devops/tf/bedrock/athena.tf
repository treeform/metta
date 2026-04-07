resource "aws_s3_bucket" "athena_results" {
  bucket = "softmax-bedrock-athena-results-${data.aws_caller_identity.current.account_id}"
}

resource "aws_glue_catalog_database" "bedrock" {
  name = "bedrock_logs"
}

resource "aws_glue_catalog_table" "invocations" {
  database_name = aws_glue_catalog_database.bedrock.name
  name          = "model_invocations"

  table_type = "EXTERNAL_TABLE"

  parameters = {
    "classification"                = "json"
    "compressionType"               = "gzip"
    "projection.enabled"            = "true"
    "projection.date.type"          = "date"
    "projection.date.range"         = "2026/04/06,NOW"
    "projection.date.format"        = "yyyy/MM/dd"
    "projection.date.interval"      = "1"
    "projection.date.interval.unit" = "DAYS"
    "projection.hour.type"          = "integer"
    "projection.hour.range"         = "0,23"
    "projection.hour.digits"        = "2"
    "storage.location.template"     = "s3://${aws_s3_bucket.bedrock_logs.id}/bedrock-logs/AWSLogs/${data.aws_caller_identity.current.account_id}/BedrockModelInvocationLogs/${data.aws_region.current.id}/$${date}/$${hour}"
  }

  partition_keys {
    name = "date"
    type = "string"
  }

  partition_keys {
    name = "hour"
    type = "string"
  }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.bedrock_logs.id}/bedrock-logs/AWSLogs/${data.aws_caller_identity.current.account_id}/BedrockModelInvocationLogs/${data.aws_region.current.id}/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"

    ser_de_info {
      serialization_library = "org.openx.data.jsonserde.JsonSerDe"
    }

    columns {
      name = "timestamp"
      type = "string"
    }
    columns {
      name = "accountid"
      type = "string"
    }
    columns {
      name = "region"
      type = "string"
    }
    columns {
      name = "requestid"
      type = "string"
    }
    columns {
      name = "operation"
      type = "string"
    }
    columns {
      name = "modelid"
      type = "string"
    }
    columns {
      name = "input"
      type = "struct<inputContentType:string,inputTokenCount:int,cacheReadInputTokenCount:int,cacheWriteInputTokenCount:int>"
    }
    columns {
      name = "output"
      type = "struct<outputContentType:string,outputTokenCount:int>"
    }
    columns {
      name = "identity"
      type = "struct<arn:string>"
    }
    columns {
      name = "inferenceregion"
      type = "string"
    }
    columns {
      name = "schematype"
      type = "string"
    }
    columns {
      name = "schemaversion"
      type = "string"
    }
  }
}

resource "aws_athena_workgroup" "bedrock" {
  name = "bedrock-logs"

  configuration {
    result_configuration {
      output_location = "s3://${aws_s3_bucket.athena_results.id}/results/"
    }

    enforce_workgroup_configuration = true
  }
}
