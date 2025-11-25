# Variables for remote state data source
# These should be provided via environment variables or terraform.tfvars

variable "remote_state_address" {
  description = "Address of the remote state to read (my-project)"
  type        = string
  sensitive   = false
}

variable "remote_state_username" {
  description = "Username for remote state authentication"
  type        = string
  sensitive   = true
}

variable "remote_state_password" {
  description = "Password for remote state authentication"
  type        = string
  sensitive   = true
}

