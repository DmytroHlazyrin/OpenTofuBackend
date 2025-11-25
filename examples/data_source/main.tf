# OpenTofu HTTP Backend Configuration for Data Source Example
# This example shows how to read state from another project
#
# Required environment variables:
#   TF_HTTP_ADDRESS        - Backend URL for this project
#   TF_HTTP_LOCK_ADDRESS   - Lock URL for this project
#   TF_HTTP_UNLOCK_ADDRESS - Unlock URL for this project
#   TF_HTTP_USERNAME       - Username for authentication
#   TF_HTTP_PASSWORD       - Password for authentication
#
# See examples/README.md for setup instructions
terraform {
  backend "http" {
    # All configuration is provided via environment variables
  }
}

# Read state from the 'my-project' backend (from examples/usage)
# Uses separate environment variables for remote state access
data "terraform_remote_state" "my_project" {
  backend = "http"
  config = {
    address  = var.remote_state_address
    username = var.remote_state_username
    password = var.remote_state_password
  }
}

resource "null_resource" "example" {
  triggers = {
    always_run = timestamp()
  }
  
  provisioner "local-exec" {
    command = "echo Hello from data source! Reading state from my-project..."
  }
}

# Example output to demonstrate state reading
output "remote_state_info" {
  description = "Information from remote state"
  value = {
    backend_type = "http"
    source       = "my-project"
    # Uncomment if my-project has outputs:
    # remote_outputs = data.terraform_remote_state.my_project.outputs
  }
}
