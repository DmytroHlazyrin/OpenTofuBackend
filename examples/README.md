# OpenTofu Backend Examples

This directory contains working examples for using the OpenTofu HTTP Backend.

## Prerequisites

1. **Running backend:**
   ```bash
   cd ../
   docker compose up -d
   ```

2. **Installed OpenTofu:**
   ```bash
   # Linux/macOS
   brew install opentofu
   # or follow: https://opentofu.org/docs/intro/install/
   ```

3. **Created users:**
   ```bash
   make user-create USERNAME=user PASSWORD=user ROLE=user
   make user-list
   ```

4. **Environment variables setup:**
   ```bash
   # Copy example
   cp env.example .env.local
   
   # Edit .env.local if needed
   # Then load variables
   source .env.local
   ```

## Examples

### 1. Basic Usage (`usage/`)

Basic example using HTTP backend for state storage.

```bash
# Load environment variables
source .env.local

# Run example
cd usage/
tofu init
tofu apply
```

**Environment variables:**
```bash
export TF_HTTP_ADDRESS="http://localhost:8000/my-project"
export TF_HTTP_LOCK_ADDRESS="http://localhost:8000/my-project/lock"
export TF_HTTP_UNLOCK_ADDRESS="http://localhost:8000/my-project/unlock"
export TF_HTTP_USERNAME="user"
export TF_HTTP_PASSWORD="user"
```

**What it does:**
- Stores state in backend (`my-project`)
- Uses lock/unlock for safety
- Creates null_resource with timestamp trigger

### 2. Data Source (`data_source/`)

Example of reading state from another project via data source.

```bash
# First create state in usage/
cd usage/
tofu init && tofu apply

# Configure variables for data_source example
cd ../
source .env.local  # Edit and uncomment data_source section

# Or set manually:
export TF_HTTP_ADDRESS="http://localhost:8000/data-source-example"
export TF_HTTP_LOCK_ADDRESS="http://localhost:8000/data-source-example/lock"
export TF_HTTP_UNLOCK_ADDRESS="http://localhost:8000/data-source-example/unlock"
export TF_VAR_remote_state_address="http://localhost:8000/my-project"
export TF_VAR_remote_state_username="user"
export TF_VAR_remote_state_password="user"

# Run data_source example
cd data_source/
tofu init
tofu plan
```

**What it does:**
- Reads state from `my-project` backend
- Demonstrates `terraform_remote_state` data source
- Stores own state in `data-source-example`

## Verification

### View Saved States

```bash
# Via curl
curl -u user:user http://localhost:8000/my-project
curl -u user:user http://localhost:8000/data-source-example

# Via admin API
curl -u admin:admin http://localhost:8000/admin/my-project/versions
```

### Check Locks

```bash
# While tofu apply is running in another terminal:
curl -u user:user http://localhost:8000/my-project/lock \
  -X LOCK \
  -H "Content-Type: application/json" \
  -d '{
    "ID": "test-lock",
    "Operation": "OperationTypeApply",
    "Info": "Manual test",
    "Who": "test-user",
    "Version": "1.6.0",
    "Created": "2025-01-01T00:00:00Z",
    "Path": "test"
  }'
# Should return 423 Locked if state is already locked
```

## Cleanup

```bash
# Remove state from backend
cd usage/
tofu state rm null_resource.example
tofu destroy

cd ../data_source/
tofu destroy

# Or via API
curl -u admin:admin -X DELETE http://localhost:8000/my-project
curl -u admin:admin -X DELETE http://localhost:8000/data-source-example
```

## Troubleshooting

### Error: Failed to get existing workspaces

```
Error: Failed to get existing workspaces: Get "http://localhost:8000/my-project": dial tcp: connection refused
```

**Solution:** Make sure backend is running: `docker compose ps`

### Error: 401 Unauthorized

```
Error: Failed to read state: 401 Unauthorized
```

**Solution:** Check credentials in backend configuration or environment variables

### Error: 423 Locked

```
Error: Error acquiring the state lock: 423 Locked
```

**Solution:** State is locked by another process. Wait or use force-unlock:
```bash
tofu force-unlock <LOCK_ID>
```

## Production Usage

### Security

⚠️ **NEVER store credentials in .tf files!**

✅ Use environment variables:
```bash
export TF_HTTP_ADDRESS="https://backend.example.com/project"
export TF_HTTP_LOCK_ADDRESS="https://backend.example.com/project/lock"
export TF_HTTP_UNLOCK_ADDRESS="https://backend.example.com/project/unlock"
export TF_HTTP_USERNAME="production-user"
export TF_HTTP_PASSWORD="secure-password"
```

✅ Or use CI/CD secrets (GitHub Actions, GitLab CI, etc.)

### Recommendations

1. **HTTPS is mandatory:**
   ```bash
   export TF_HTTP_ADDRESS="https://backend.example.com/project"
   ```

2. **Separate states for environments:**
   ```bash
   # Development
   export TF_HTTP_ADDRESS="https://backend.example.com/myapp-dev"
   
   # Staging
   export TF_HTTP_ADDRESS="https://backend.example.com/myapp-staging"
   
   # Production
   export TF_HTTP_ADDRESS="https://backend.example.com/myapp-production"
   ```

3. **RBAC users:**
   - `readonly` - for CI/CD planning
   - `user` - for apply operations
   - `admin` - for administration only

4. **Storing variables:**
   - Local: use password manager or `.env.local` (add to .gitignore)
   - CI/CD: store in secrets (GitHub Secrets, GitLab Variables, Vault)
   - Production: use AWS Secrets Manager / Azure Key Vault / HashiCorp Vault
