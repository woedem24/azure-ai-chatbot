terraform {
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0" # v4 required for azurerm_function_app_flex_consumption
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.5"
    }
  }
  required_version = ">= 1.5.0"
}

provider "azurerm" {
  subscription_id = var.subscription_id # Required by azurerm v4
  features {
    key_vault {
      purge_soft_delete_on_destroy    = true
      recover_soft_deleted_key_vaults = true
    }
  }
}

# ─────────────────────────────────────────────
# Random suffix to ensure globally unique names
# ─────────────────────────────────────────────
resource "random_string" "suffix" {
  length  = 6
  special = false
  upper   = false
}

locals {
  suffix = random_string.suffix.result
  tags = {
    project     = var.project_name
    environment = var.environment
    managed_by  = "terraform"
  }
}

# ─────────────────────────────────────────────
# Resource Group
# ─────────────────────────────────────────────
resource "azurerm_resource_group" "main" {
  name     = var.resource_group_name
  location = var.resource_group_location
  tags     = local.tags
}

# ─────────────────────────────────────────────
# Storage Account (required by Azure Functions)
# ─────────────────────────────────────────────
resource "azurerm_storage_account" "functions" {
  name                     = "st${var.project_name}${local.suffix}"
  resource_group_name      = azurerm_resource_group.main.name
  location                 = var.location
  account_tier             = "Standard"
  account_replication_type = "LRS" # Locally redundant — cheapest for dev/portfolio
  tags                     = local.tags
}

# ─────────────────────────────────────────────
# Application Insights (monitoring & logging)
# ─────────────────────────────────────────────
resource "azurerm_log_analytics_workspace" "main" {
  name                = "law-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  sku                 = "PerGB2018"
  retention_in_days   = 30 # Keep costs low — only 30 days of logs
  tags                = local.tags
}

resource "azurerm_application_insights" "main" {
  name                = "appi-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  workspace_id        = azurerm_log_analytics_workspace.main.id
  application_type    = "web"
  tags                = local.tags
}

# ─────────────────────────────────────────────
# Azure Function App (Flex Consumption plan)
# Flex Consumption = current-gen serverless. Scales to zero,
# pay-per-use, replaces the retiring Linux Y1 Consumption SKU.
# ─────────────────────────────────────────────
resource "azurerm_service_plan" "functions" {
  name                = "asp-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  os_type             = "Linux"
  sku_name            = "FC1" # FC1 = Flex Consumption (serverless, current generation)
  tags                = local.tags
}

# Blob container that Flex Consumption uses to stage deployment packages
resource "azurerm_storage_container" "deployments" {
  name                  = "deployments"
  storage_account_id    = azurerm_storage_account.functions.id
  container_access_type = "private"
}

resource "azurerm_function_app_flex_consumption" "main" {
  name                = "func-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  service_plan_id     = azurerm_service_plan.functions.id

  storage_container_type      = "blobContainer"
  storage_container_endpoint  = "${azurerm_storage_account.functions.primary_blob_endpoint}${azurerm_storage_container.deployments.name}"
  storage_authentication_type = "StorageAccountConnectionString"
  storage_access_key          = azurerm_storage_account.functions.primary_access_key

  runtime_name    = "python"
  runtime_version = "3.12"

  instance_memory_in_mb = 2048

  # Rate-limit state in the app is per-instance, so the effective global
  # cap is (limit x instance count). At 40 this turned a documented
  # 45 req/min into 1,800 req/min against an anonymous, billable
  # GPT-4o endpoint. Keep this low for a public demo; raise it only
  # alongside a shared limiter (APIM / Front Door / Redis).
  maximum_instance_count = 2

  identity {
    type = "SystemAssigned" # Managed identity — lets the app read Key Vault without passwords
  }

  site_config {
    application_insights_connection_string = azurerm_application_insights.main.connection_string
    application_insights_key               = azurerm_application_insights.main.instrumentation_key

    # Allow the GitHub Pages demo UI (and local dev) to call the API from the browser
    cors {
      allowed_origins = [
        "https://woedem24.github.io",
        "http://localhost:8080",
      ]
    }
  }

  app_settings = {
    # Versionless URIs -> always resolve the latest secret version (survives key rotation)
    "COSMOS_DB_CONNECTION_STRING" = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.cosmos_connection.versionless_id})"
    "OPENAI_API_KEY"              = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.openai_api_key.versionless_id})"
    "OPENAI_ENDPOINT"             = "@Microsoft.KeyVault(SecretUri=${azurerm_key_vault_secret.openai_endpoint.versionless_id})"
    "OPENAI_DEPLOYMENT_NAME"      = "gpt-4o"
  }

  tags = local.tags
}

# ─────────────────────────────────────────────
# Cosmos DB (Serverless = pay per RU consumed, not reserved)
# Best for chatbots: bursty, irregular traffic.
# Cost: ~$0.25 per million RUs.
# ─────────────────────────────────────────────
resource "azurerm_cosmosdb_account" "main" {
  name                = "cosmos-${var.project_name}-${local.suffix}"
  resource_group_name = azurerm_resource_group.main.name
  location            = var.location
  offer_type          = "Standard"
  kind                = "GlobalDocumentDB"

  capabilities {
    name = "EnableServerless" # Serverless mode — no minimum RU/s reservation
  }

  consistency_policy {
    consistency_level = "Session" # Balanced: consistent reads within session, low cost
  }

  geo_location {
    location          = var.location
    failover_priority = 0
  }

  tags = local.tags
}

resource "azurerm_cosmosdb_sql_database" "main" {
  name                = "chatbot-db"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
}

resource "azurerm_cosmosdb_sql_container" "conversations" {
  name                = "conversations"
  resource_group_name = azurerm_resource_group.main.name
  account_name        = azurerm_cosmosdb_account.main.name
  database_name       = azurerm_cosmosdb_sql_database.main.name
  partition_key_paths = ["/userId"] # Partition by user — ensures fast lookups per user

  # Auto-delete conversations older than 90 days (saves storage cost)
  default_ttl = 7776000 # 90 days in seconds
}

# NOTE: a "user_profiles" container used to be provisioned here for
# get_user_profile()/save_user_profile() in cosmos_client.py. Neither
# function was ever called, so both the code and this container have
# been removed rather than left as dead infrastructure.

# ─────────────────────────────────────────────
# Key Vault (secrets management)
# ─────────────────────────────────────────────
data "azurerm_client_config" "current" {}

resource "azurerm_key_vault" "main" {
  name                        = "kv-${var.project_name}-${local.suffix}"
  resource_group_name         = azurerm_resource_group.main.name
  location                    = var.location
  enabled_for_disk_encryption = false
  tenant_id                   = data.azurerm_client_config.current.tenant_id
  soft_delete_retention_days  = 7
  purge_protection_enabled    = false # Set true for production/compliance
  sku_name                    = "standard"
  tags                        = local.tags
}

# Your user account can view/edit secrets
resource "azurerm_key_vault_access_policy" "user" {
  key_vault_id = azurerm_key_vault.main.id
  tenant_id    = data.azurerm_client_config.current.tenant_id
  object_id    = data.azurerm_client_config.current.object_id

  secret_permissions = [
    "Get", "List", "Set", "Delete", "Purge", "Recover"
  ]
}

# Function App managed identity can READ secrets (not write — least privilege)
resource "azurerm_key_vault_access_policy" "function_app" {
  key_vault_id = azurerm_key_vault.main.id
  tenant_id    = azurerm_function_app_flex_consumption.main.identity[0].tenant_id
  object_id    = azurerm_function_app_flex_consumption.main.identity[0].principal_id

  secret_permissions = [
    "Get", "List"
  ]
}

# ─────────────────────────────────────────────
# Key Vault Secrets
# ─────────────────────────────────────────────
resource "azurerm_key_vault_secret" "cosmos_connection" {
  name         = "cosmos-db-connection-string"
  value        = azurerm_cosmosdb_account.main.primary_sql_connection_string
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.user]
}

resource "azurerm_key_vault_secret" "openai_api_key" {
  name         = "openai-api-key"
  value        = var.openai_api_key
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.user]
}

resource "azurerm_key_vault_secret" "openai_endpoint" {
  name         = "openai-endpoint"
  value        = var.openai_endpoint
  key_vault_id = azurerm_key_vault.main.id

  depends_on = [azurerm_key_vault_access_policy.user]
}
