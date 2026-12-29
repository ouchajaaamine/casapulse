output "tfstate_bucket" {
  value = aws_s3_bucket.tfstate.bucket
}

output "data_bucket" {
  value = aws_s3_bucket.data.bucket
}

output "node_instance_profile" {
  value = aws_iam_instance_profile.node.name
}

output "eip_allocation_id" {
  value = aws_eip.node.allocation_id
}

output "eip_public_ip" {
  value = aws_eip.node.public_ip
}

output "ci_plan_role_arn" {
  value = aws_iam_role.ci_plan.arn
}
