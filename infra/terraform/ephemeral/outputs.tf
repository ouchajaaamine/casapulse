output "instance_id" {
  value = aws_instance.node.id
}

output "public_ip" {
  value = local.persistent.eip_public_ip
}

output "ssh" {
  value = "ssh -i ~/.ssh/casapulse ubuntu@${local.persistent.eip_public_ip}"
}
