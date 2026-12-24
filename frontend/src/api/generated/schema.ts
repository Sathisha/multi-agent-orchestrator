/**
 * GENERATED FILE, do not edit. Source: docs/api/openapi.json
 * Regenerate with `make api-client` (or `npm run gen:api` after exporting the spec).
 */

export interface paths {
    "/api/v1/auth/register": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Register User
         * @description Register a new user.
         *
         *     Only available when SECURITY_ALLOW_SELF_REGISTRATION is true. The new
         *     user gets the default role (standard_user unless changed).
         */
        post: operations["register_user_api_v1_auth_register_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/login": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Login User
         * @description Authenticate user and return access tokens.
         *
         *     Returns JWT access and refresh tokens for authenticated user.
         */
        post: operations["login_user_api_v1_auth_login_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Refresh Token
         * @description Refresh access token using refresh token.
         *
         *     Takes {"refresh_token": "..."} as JSON (not a query parameter, so the token
         *     stays out of URLs and access logs). Returns new access and refresh tokens.
         */
        post: operations["refresh_token_api_v1_auth_refresh_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Current User Profile
         * @description Get current user profile information.
         *
         *     Returns the authenticated user's profile data.
         */
        get: operations["get_current_user_profile_api_v1_auth_me_get"];
        /**
         * Update User Profile
         * @description Update current user profile information.
         *
         *     Allows users to update their own profile data.
         */
        put: operations["update_user_profile_api_v1_auth_me_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/me/permissions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get My Permissions
         * @description The current user's roles and effective permissions.
         *
         *     Read from the database with the same lookup the API's permission checks
         *     use (RBACService), so the frontend can hide pages and actions the user
         *     would be refused. A system admin passes every check.
         */
        get: operations["get_my_permissions_api_v1_auth_me_permissions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/change-password": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Change Password
         * @description Change user password.
         *
         *     Requires current password for verification.
         */
        post: operations["change_password_api_v1_auth_change_password_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/reset-password": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reset Password
         * @description Reset a user's password (admin only).
         *
         *     Self-service reset (e.g. by email link) is not implemented; users
         *     change their own password with /auth/change-password.
         */
        post: operations["reset_password_api_v1_auth_reset_password_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Logout User
         * @description Logout user.
         */
        post: operations["logout_user_api_v1_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/users": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Users
         * @description List all users (admin only).
         */
        get: operations["list_users_api_v1_auth_users_get"];
        put?: never;
        /**
         * Create User Admin
         * @description Create a new user (admin only).
         *
         *     Creates a new user account with specified roles.
         */
        post: operations["create_user_admin_api_v1_auth_users_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/users/{user_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get User
         * @description Get user by ID (admin only).
         */
        get: operations["get_user_api_v1_auth_users__user_id__get"];
        /**
         * Update User Admin
         * @description Update user details (admin only).
         *
         *     Allows admins to update user information and role assignments.
         */
        put: operations["update_user_admin_api_v1_auth_users__user_id__put"];
        post?: never;
        /**
         * Delete User
         * @description Delete/deactivate a user (admin only).
         *
         *     Sets the user's is_active flag to False instead of hard delete.
         */
        delete: operations["delete_user_api_v1_auth_users__user_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Roles
         * @description List all available roles (admin only).
         */
        get: operations["list_roles_api_v1_auth_roles_get"];
        put?: never;
        /**
         * Create Role
         * @description Create a new role (admin only).
         *
         *     Creates a new role with specified permissions.
         */
        post: operations["create_role_api_v1_auth_roles_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/users/{user_id}/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get User Roles
         * @description Get roles assigned to a user (admin only).
         */
        get: operations["get_user_roles_api_v1_auth_users__user_id__roles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/users/{user_id}/roles/{role_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Assign Role To User
         * @description Assign a role to a user (admin only).
         */
        post: operations["assign_role_to_user_api_v1_auth_users__user_id__roles__role_id__post"];
        /**
         * Remove Role From User
         * @description Remove a role from a user (admin only).
         */
        delete: operations["remove_role_from_user_api_v1_auth_users__user_id__roles__role_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/roles/{role_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Role
         * @description Get role details.
         */
        get: operations["get_role_api_v1_auth_roles__role_id__get"];
        /**
         * Update Role
         * @description Update a role (admin only).
         *
         *     Updates role name, description, and/or permissions.
         */
        put: operations["update_role_api_v1_auth_roles__role_id__put"];
        post?: never;
        /**
         * Delete Role
         * @description Delete a role (admin only).
         *
         *     Prevents deletion of system roles.
         */
        delete: operations["delete_role_api_v1_auth_roles__role_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/permissions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Permissions
         * @description List all available permissions (admin only).
         */
        get: operations["list_permissions_api_v1_auth_permissions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-oauth/client-metadata.json": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Oauth Client Metadata
         * @description This install's OAuth Client ID Metadata Document (MCP authorization
         *     spec). 404 unless MCP_OAUTH_CLIENT_METADATA_URL is set; that URL must
         *     reach this route over HTTPS.
         */
        get: operations["oauth_client_metadata_api_v1_mcp_oauth_client_metadata_json_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/auth/roles/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Roles
         * @description List all available roles (authenticated users).
         */
        get: operations["list_roles_api_v1_auth_roles__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/{workflow_id}/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Workflow Roles
         * @description List roles assigned to a workflow.
         */
        get: operations["list_workflow_roles_api_v1_workflows__workflow_id__roles_get"];
        put?: never;
        /**
         * Assign Workflow Role
         * @description Assign a role to a workflow.
         */
        post: operations["assign_workflow_role_api_v1_workflows__workflow_id__roles_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/workflows/{workflow_id}/roles/{role_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Revoke Workflow Role
         * @description Remove a role from a workflow.
         */
        delete: operations["revoke_workflow_role_api_v1_workflows__workflow_id__roles__role_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/api-keys/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Api Keys
         * @description List all API keys for the current user.
         */
        get: operations["list_api_keys_api_v1_api_keys__get"];
        put?: never;
        /**
         * Create Api Key
         * @description Create a new API key for the current user.
         *
         *     The API key will be returned only once. Make sure to save it securely.
         */
        post: operations["create_api_key_api_v1_api_keys__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/api-keys/{api_key_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Api Key
         * @description Get details of a specific API key.
         */
        get: operations["get_api_key_api_v1_api_keys__api_key_id__get"];
        /**
         * Update Api Key
         * @description Update an API key's name, description, or permissions.
         */
        put: operations["update_api_key_api_v1_api_keys__api_key_id__put"];
        post?: never;
        /**
         * Revoke Api Key
         * @description Revoke an API key. This action cannot be undone.
         */
        delete: operations["revoke_api_key_api_v1_api_keys__api_key_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/api-keys/{api_key_id}/usage": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Api Key Usage
         * @description Get usage statistics for an API key.
         */
        get: operations["get_api_key_usage_api_v1_api_keys__api_key_id__usage_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/api-keys/admin/all": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List All Api Keys
         * @description List all API keys in the system (admin only).
         */
        get: operations["list_all_api_keys_api_v1_api_keys_admin_all_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/api-keys/admin/cleanup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cleanup Expired Api Keys
         * @description Clean up expired API keys (admin only).
         */
        post: operations["cleanup_expired_api_keys_api_v1_api_keys_admin_cleanup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Agents
         * @description List agents
         */
        get: operations["list_agents_api_v1_agents_get"];
        put?: never;
        /**
         * Create Agent
         * @description Create a new agent
         */
        post: operations["create_agent_api_v1_agents_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/deleted": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Deleted Agents
         * @description List deleted agents, last deleted first
         */
        get: operations["list_deleted_agents_api_v1_agents_deleted_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Agent
         * @description Get agent by ID
         */
        get: operations["get_agent_api_v1_agents__agent_id__get"];
        /**
         * Update Agent
         * @description Update agent
         */
        put: operations["update_agent_api_v1_agents__agent_id__put"];
        post?: never;
        /**
         * Delete Agent
         * @description Delete agent
         *
         *     It can no longer be opened or run until it is restored. Its past runs and its
         *     memories are kept.
         *     Answers 409, naming the workflows, while any workflow uses the agent.
         */
        delete: operations["delete_agent_api_v1_agents__agent_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/activate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Activate Agent
         * @description Activate agent
         */
        post: operations["activate_agent_api_v1_agents__agent_id__activate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/deactivate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Deactivate Agent
         * @description Deactivate agent
         */
        post: operations["deactivate_agent_api_v1_agents__agent_id__deactivate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Restore Agent
         * @description Restore a deleted agent
         *
         *     It comes back with its configuration, status, roles, knowledge sources and
         *     memories. If another agent has its name now, "(restored)" is added to it.
         */
        post: operations["restore_agent_api_v1_agents__agent_id__restore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/statistics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Agent Statistics
         * @description Get agent usage statistics
         */
        get: operations["get_agent_statistics_api_v1_agents__agent_id__statistics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/deployments": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Deployments
         * @description List agent deployments
         */
        get: operations["list_deployments_api_v1_agents__agent_id__deployments_get"];
        put?: never;
        /**
         * Create Deployment
         * @description Create agent deployment
         */
        post: operations["create_deployment_api_v1_agents__agent_id__deployments_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/deployments/{deployment_id}/deploy": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Deploy Agent
         * @description Deploy agent
         */
        post: operations["deploy_agent_api_v1_agents_deployments__deployment_id__deploy_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Execute Agent
         * @description Execute agent
         */
        post: operations["execute_agent_api_v1_agents__agent_id__execute_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/executions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Executions
         * @description List agent executions
         */
        get: operations["list_executions_api_v1_agents__agent_id__executions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/memories": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Memories
         * @description List an agent's memories, newest first
         */
        get: operations["list_memories_api_v1_agents__agent_id__memories_get"];
        put?: never;
        /**
         * Create Memory
         * @description Create agent memory
         */
        post: operations["create_memory_api_v1_agents__agent_id__memories_post"];
        /**
         * Clear Memories
         * @description Delete all of an agent's memories (database rows and vectors)
         */
        delete: operations["clear_memories_api_v1_agents__agent_id__memories_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/memories/{memory_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Memory
         * @description Delete one of an agent's memories
         */
        delete: operations["delete_memory_api_v1_agents__agent_id__memories__memory_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/memories/{memory_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Memory
         * @description Get and access a specific memory
         */
        get: operations["get_memory_api_v1_agents_memories__memory_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/refine-prompt": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Refine Agent Prompt
         * @description Refine an agent's system prompt using AI for better clarity and effectiveness.
         */
        post: operations["refine_agent_prompt_api_v1_agents_refine_prompt_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Agent Roles
         * @description Get all roles assigned to an agent.
         */
        get: operations["list_agent_roles_api_v1_agents__agent_id__roles_get"];
        put?: never;
        /**
         * Assign Role To Agent
         * @description Assign a role to an agent with specific access type.
         *
         *     Only service users and super admins can assign roles to agents.
         */
        post: operations["assign_role_to_agent_api_v1_agents__agent_id__roles_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agents/{agent_id}/roles/{role_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove Role From Agent
         * @description Remove a role from an agent.
         */
        delete: operations["remove_role_from_agent_api_v1_agents__agent_id__roles__role_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/{agent_id}/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Execute Agent
         * @description Execute an agent asynchronously.
         */
        post: operations["execute_agent_api_v1_agent_executor__agent_id__execute_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/executions/{execution_id}/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Stop Execution
         * @description Stop a running agent execution.
         */
        post: operations["stop_execution_api_v1_agent_executor_executions__execution_id__stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/executions/{execution_id}/restart": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Restart Execution
         * @description Restart a failed or cancelled agent execution.
         */
        post: operations["restart_execution_api_v1_agent_executor_executions__execution_id__restart_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/executions/{execution_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Execution Status
         * @description Get the status of an agent execution.
         */
        get: operations["get_execution_status_api_v1_agent_executor_executions__execution_id__status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/executions/{execution_id}/guardrails": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Agent Run Guardrails
         * @description Every guardrail check of an agent run and what it decided.
         *
         *     Checks are saved when the run finishes or pauses, so a running one may show none yet.
         */
        get: operations["get_agent_run_guardrails_api_v1_agent_executor_executions__execution_id__guardrails_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/executions/active": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Active Executions
         * @description List all currently active executions.
         */
        get: operations["list_active_executions_api_v1_agent_executor_executions_active_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/{agent_id}/executions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Agent Executions
         * @description List executions for a specific agent.
         */
        get: operations["list_agent_executions_api_v1_agent_executor__agent_id__executions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/cleanup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cleanup Stale Executions
         * @description Clean up stale executions.
         */
        post: operations["cleanup_stale_executions_api_v1_agent_executor_cleanup_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/system/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get System Status
         * @description Get overall system status.
         */
        get: operations["get_system_status_api_v1_agent_executor_system_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-executor/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Executor Health Check
         * @description Health check for the agent executor service.
         */
        get: operations["executor_health_check_api_v1_agent_executor_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tools": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Tools
         * @description List tools with optional filtering.
         */
        get: operations["list_tools_api_v1_tools_get"];
        put?: never;
        /**
         * Create Tool
         * @description Create a new custom tool.
         */
        post: operations["create_tool_api_v1_tools_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tools/{tool_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Tool
         * @description Get a tool by ID.
         */
        get: operations["get_tool_api_v1_tools__tool_id__get"];
        /**
         * Update Tool
         * @description Update an existing tool. Only the fields sent are changed.
         */
        put: operations["update_tool_api_v1_tools__tool_id__put"];
        post?: never;
        /**
         * Delete Tool
         * @description Delete a tool.
         */
        delete: operations["delete_tool_api_v1_tools__tool_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tools/{tool_id}/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Validate Tool
         * @description Validate a tool's code.
         */
        post: operations["validate_tool_api_v1_tools__tool_id__validate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tools/{tool_id}/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Execute Tool
         * @description Execute a tool.
         */
        post: operations["execute_tool_api_v1_tools__tool_id__execute_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tools/templates/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Tool Templates */
        get: operations["get_tool_templates_api_v1_tools_templates__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tools/discover/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Discover Tools */
        get: operations["discover_tools_api_v1_tools_discover__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm-models/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Llm Models
         * @description List all LLM models.
         */
        get: operations["list_llm_models_api_v1_llm_models__get"];
        put?: never;
        /**
         * Create Llm Model
         * @description Create a new LLM model.
         */
        post: operations["create_llm_model_api_v1_llm_models__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm-models/retirements": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Model Retirements
         * @description Models in use that OpenAI has shut down or will, with the agents and workflow steps set to use them.
         */
        get: operations["list_model_retirements_api_v1_llm_models_retirements_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm-models/discover-ollama": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Discover Ollama Models
         * @description Discover LLM models available via Ollama.
         */
        get: operations["discover_ollama_models_api_v1_llm_models_discover_ollama_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm-models/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test Llm Model
         * @description Start a background test for a specific LLM model.
         */
        post: operations["test_llm_model_api_v1_llm_models_test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm-models/test-vision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test Vision Model
         * @description Start a background vision test for a specific LLM model.
         */
        post: operations["test_vision_model_api_v1_llm_models_test_vision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm-models/test/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Test Status
         * @description Get the status and result of a test job.
         */
        get: operations["get_test_status_api_v1_llm_models_test__job_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/llm-models/{model_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Llm Model
         * @description Get a specific LLM model by ID.
         */
        get: operations["get_llm_model_api_v1_llm_models__model_id__get"];
        /**
         * Update Llm Model
         * @description Update an LLM model.
         */
        put: operations["update_llm_model_api_v1_llm_models__model_id__put"];
        post?: never;
        /**
         * Delete Llm Model
         * @description Delete an LLM model.
         */
        delete: operations["delete_llm_model_api_v1_llm_models__model_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Chains
         * @description List all orchestration chains with optional filtering.
         *
         *     Returns a lightweight list of chains including metadata like node counts and execution history summary.
         *     Use this endpoint for population chain lists in the UI.
         */
        get: operations["list_chains_api_v1_chains_get"];
        put?: never;
        /**
         * Create Chain
         * @description Create a new chain orchestration workflow.
         *
         *     This endpoint initializes a new chain and its associated nodes and edges.
         *     If no nodes are provided, it automatically creates default START and END nodes.
         *
         *     - **name**: Descriptive name for the chain.
         *     - **nodes**: List of orchestration nodes (optional).
         *     - **edges**: List of connections between nodes (optional).
         */
        post: operations["create_chain_api_v1_chains_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/deleted": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Deleted Chains
         * @description List deleted chains, last deleted first.
         */
        get: operations["list_deleted_chains_api_v1_chains_deleted_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/deleted/{chain_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Deleted Chain
         * @description Get a deleted chain and its steps. Its runs are at `/chains/{chain_id}/executions`.
         */
        get: operations["get_deleted_chain_api_v1_chains_deleted__chain_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/{chain_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Chain
         * @description Get full details of a specific chain.
         *
         *     Returns the complete chain configuration, including all nodes, edges, and schemas.
         *     Required for rendering the visual Chain Builder canvas.
         */
        get: operations["get_chain_api_v1_chains__chain_id__get"];
        /**
         * Update Chain
         * @description Update an existing chain configuration.
         *
         *     Supports partial updates of metadata and full replacement of node/edge graphs.
         *     When updating nodes or edges, the existing graph is replaced with the new one.
         */
        put: operations["update_chain_api_v1_chains__chain_id__put"];
        post?: never;
        /**
         * Delete Chain
         * @description Delete a chain.
         *
         *     It can no longer be opened or run until it is restored. Its past runs and chats stay readable by id.
         *     Answers 409 while a run is in progress.
         */
        delete: operations["delete_chain_api_v1_chains__chain_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/{chain_id}/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Restore Chain
         * @description Restore a deleted chain.
         *
         *     It comes back as it was, with its status, runs and chats. Answers 409, naming the
         *     agents, if it uses deleted agents; `restore_agents` restores those too and also
         *     needs `agent.manage`. An agent whose name was taken gets "(restored)" added to it.
         */
        post: operations["restore_chain_api_v1_chains__chain_id__restore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/{chain_id}/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Validate Chain
         * @description Validate chain structure and configuration.
         *
         *     Checks for cycles, invalid agent references, disconnected nodes, etc.
         */
        post: operations["validate_chain_api_v1_chains__chain_id__validate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/{chain_id}/execute": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Execute Chain
         * @description Execute a chain.
         *
         *     Starts asynchronous execution of the chain with the provided input data.
         */
        post: operations["execute_chain_api_v1_chains__chain_id__execute_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/{chain_id}/executions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Chain Executions
         * @description Get execution history for a chain.
         */
        get: operations["get_chain_executions_api_v1_chains__chain_id__executions_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/executions/{execution_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Execution
         * @description Get detailed execution information.
         *
         *     - **detailed**: Returns full execution history, node results, and states (default).
         *     - **simple**: Returns only the final output data (optimized for 3rd party consumption).
         */
        get: operations["get_execution_api_v1_chains_executions__execution_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/executions/{execution_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Execution Status
         * @description Get quick status of an execution (for polling).
         */
        get: operations["get_execution_status_api_v1_chains_executions__execution_id__status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/executions/{execution_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Execution
         * @description Cancel a running execution.
         */
        post: operations["cancel_execution_api_v1_chains_executions__execution_id__cancel_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/executions/{execution_id}/logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Execution Logs
         * @description Get logs for an execution.
         */
        get: operations["get_execution_logs_api_v1_chains_executions__execution_id__logs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chains/executions/{execution_id}/guardrails": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Chain Run Guardrails
         * @description Every guardrail check of a workflow run's agent steps and what it decided.
         *
         *     A step's checks are saved when the step finishes or pauses.
         */
        get: operations["get_chain_run_guardrails_api_v1_chains_executions__execution_id__guardrails_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat/sessions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Sessions
         * @description List chat sessions for the current user.
         */
        get: operations["list_sessions_api_v1_chat_sessions_get"];
        put?: never;
        /**
         * Create Session
         * @description Create a new chat session linked to a specific chain.
         */
        post: operations["create_session_api_v1_chat_sessions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat/sessions/{session_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Session
         * @description Get a specific chat session with its messages.
         */
        get: operations["get_session_api_v1_chat_sessions__session_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/chat/sessions/{session_id}/messages": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Send Message
         * @description Send a message to the chat session and execute the chain to get a response.
         */
        post: operations["send_message_api_v1_chat_sessions__session_id__messages_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-templates/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Templates
         * @description List all available agent templates.
         */
        get: operations["list_templates_api_v1_agent_templates__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-templates/{template_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Template
         * @description Get a specific template by ID.
         */
        get: operations["get_template_api_v1_agent_templates__template_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-templates/{template_id}/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Template Config
         * @description Get the default configuration for a template.
         */
        get: operations["get_template_config_api_v1_agent_templates__template_id__config_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-templates/apply-config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Apply Template Config
         * @description Apply a template with optional overrides.
         */
        post: operations["apply_template_config_api_v1_agent_templates_apply_config_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-templates/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Validate Template Config
         * @description Validate a configuration against a template.
         */
        post: operations["validate_template_config_api_v1_agent_templates_validate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/agent-templates/types/{agent_type}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Templates By Type
         * @description List templates filtered by agent type.
         */
        get: operations["list_templates_by_type_api_v1_agent_templates_types__agent_type__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/logs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Audit Logs
         * @description Retrieve audit logs with filtering, pagination, and search capabilities.
         */
        get: operations["get_audit_logs_api_v1_audit_logs_get"];
        put?: never;
        /**
         * Create Audit Log
         * @description Create a custom audit log entry.
         */
        post: operations["create_audit_log_api_v1_audit_logs_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/logs/{event_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Audit Log
         * @description Retrieve a specific audit log entry by event ID.
         */
        get: operations["get_audit_log_api_v1_audit_logs__event_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/statistics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Audit Statistics
         * @description Get audit log statistics and analytics.
         */
        get: operations["get_audit_statistics_api_v1_audit_statistics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/reports/compliance": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Generate Compliance Report
         * @description Generate a comprehensive compliance report.
         */
        post: operations["generate_compliance_report_api_v1_audit_reports_compliance_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Export Audit Logs
         * @description Export audit logs in various formats for compliance and analysis.
         */
        post: operations["export_audit_logs_api_v1_audit_export_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/verify-integrity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Verify Audit Integrity
         * @description Verify the cryptographic integrity of audit logs.
         */
        post: operations["verify_audit_integrity_api_v1_audit_verify_integrity_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/audit/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Audit Health Check
         * @description Health check endpoint for the audit service.
         */
        get: operations["audit_health_check_api_v1_audit_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Mcp Servers
         * @description List MCP servers with optional filtering.
         */
        get: operations["list_mcp_servers_api_v1_mcp_servers__get"];
        put?: never;
        /**
         * Create Mcp Server
         * @description Create a new MCP server configuration.
         */
        post: operations["create_mcp_server_api_v1_mcp_servers__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/{server_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Mcp Server
         * @description Get an MCP server by ID.
         */
        get: operations["get_mcp_server_api_v1_mcp_servers__server_id__get"];
        /**
         * Update Mcp Server
         * @description Update an existing MCP server. Omitted fields keep their value; secrets
         *     sent back as "********" keep the stored value.
         */
        put: operations["update_mcp_server_api_v1_mcp_servers__server_id__put"];
        post?: never;
        /**
         * Delete Mcp Server
         * @description Delete an MCP server.
         */
        delete: operations["delete_mcp_server_api_v1_mcp_servers__server_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/{server_id}/connect": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Connect To Server
         * @description Manually connect (introspect) to an MCP server.
         */
        post: operations["connect_to_server_api_v1_mcp_servers__server_id__connect_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/{server_id}/introspect": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Introspect Server
         * @description Trigger full introspection of an MCP server.
         */
        post: operations["introspect_server_api_v1_mcp_servers__server_id__introspect_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/{server_id}/resources/read": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Read Resource
         * @description Read a specific resource from an MCP server.
         */
        post: operations["read_resource_api_v1_mcp_servers__server_id__resources_read_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/{server_id}/prompts/{prompt_name}/get": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Get Prompt
         * @description Get a prompt from an MCP server.
         */
        post: operations["get_prompt_api_v1_mcp_servers__server_id__prompts__prompt_name__get_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/oauth/callback": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Oauth Callback
         * @description Finish an OAuth authorization.
         *
         *     The authorization server redirects the browser to the frontend's
         *     /mcp/oauth/callback page (MCP_OAUTH_REDIRECT_URL), which posts the query
         *     parameters here. Only the user who started the authorization can finish
         *     it, once, within 10 minutes.
         */
        post: operations["oauth_callback_api_v1_mcp_servers_oauth_callback_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/{server_id}/oauth/authorize": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Oauth Authorize
         * @description Start an OAuth authorization for a server with auth type "oauth".
         *
         *     Discovers the server's authorization server, registers this install as a
         *     client if needed, and returns the URL to open in the browser.
         */
        post: operations["oauth_authorize_api_v1_mcp_servers__server_id__oauth_authorize_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/{server_id}/oauth": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Oauth Revoke
         * @description Forget the server's OAuth tokens and client registration.
         */
        delete: operations["oauth_revoke_api_v1_mcp_servers__server_id__oauth_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-servers/protocols/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Supported Protocols
         * @description Transports and auth types the MCP client supports.
         */
        get: operations["get_supported_protocols_api_v1_mcp_servers_protocols__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-bridge/discover": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Discover Available Servers
         * @description Discover available MCP servers from the bridge by querying its /servers endpoint.
         *     Returns a list of server names and their configurations.
         */
        get: operations["discover_available_servers_api_v1_mcp_bridge_discover_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/mcp-bridge/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Check Bridge Health
         * @description Check if the MCP bridge is running and healthy
         */
        get: operations["check_bridge_health_api_v1_mcp_bridge_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/sources/website": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Add Website Source
         * @description Add a website as a RAG source.
         */
        post: operations["add_website_source_api_v1_rag_sources_website_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/sources/pdf": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Upload Pdf Source
         * @description Upload a PDF as a RAG source.
         */
        post: operations["upload_pdf_source_api_v1_rag_sources_pdf_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Rag Sources
         * @description List all RAG sources accessible to the current user (owned, public, or role-granted).
         */
        get: operations["list_rag_sources_api_v1_rag_sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/sources/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Rag Source
         * @description Delete a RAG source.
         */
        delete: operations["delete_rag_source_api_v1_rag_sources__source_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/query": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Query Rag
         * @description Test query against user's RAG sources.
         */
        post: operations["query_rag_api_v1_rag_query_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/agents/{agent_id}/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Agent Sources
         * @description List RAG sources assigned to an agent.
         */
        get: operations["list_agent_sources_api_v1_rag_agents__agent_id__sources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/agents/{agent_id}/sources/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Assign Source
         * @description Assign a RAG source to an agent.
         */
        post: operations["assign_source_api_v1_rag_agents__agent_id__sources__source_id__post"];
        /**
         * Remove Assignment
         * @description Remove a RAG source assignment from an agent.
         */
        delete: operations["remove_assignment_api_v1_rag_agents__agent_id__sources__source_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/sources/{source_id}/roles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Source Roles
         * @description Get role assignments for a RAG source (owner only).
         */
        get: operations["get_source_roles_api_v1_rag_sources__source_id__roles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/sources/{source_id}/roles/{role_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Assign Role To Source
         * @description Assign a role to a RAG source (owner only).
         */
        post: operations["assign_role_to_source_api_v1_rag_sources__source_id__roles__role_id__post"];
        /**
         * Remove Role From Source
         * @description Remove a role from a RAG source (owner only).
         */
        delete: operations["remove_role_from_source_api_v1_rag_sources__source_id__roles__role_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/rag/sources/{source_id}/visibility": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /**
         * Update Source Visibility
         * @description Toggle public/private status of a RAG source (owner only).
         */
        patch: operations["update_source_visibility_api_v1_rag_sources__source_id__visibility_patch"];
        trace?: never;
    };
    "/api/v1/monitoring/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Health Status
         * @description Get overall system health status
         *
         *     Returns comprehensive health information including:
         *     - Overall system status
         *     - Individual component health checks
         *     - Performance metrics
         *     - Error details if any
         */
        get: operations["get_health_status_api_v1_monitoring_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/health/{component}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Component Health
         * @description Get health status for a specific component
         *
         *     Args:
         *         component: Component name (database, redis, system_resources, etc.)
         */
        get: operations["get_component_health_api_v1_monitoring_health__component__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Metrics
         * @description Get Prometheus metrics data
         *
         *     Returns metrics in Prometheus format for scraping
         */
        get: operations["get_metrics_api_v1_monitoring_metrics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/metrics/history": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Metrics History
         * @description Get historical metrics data from Prometheus
         */
        get: operations["get_metrics_history_api_v1_monitoring_metrics_history_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/alerts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Active Alerts
         * @description Get active system alerts
         *
         *     Requires authentication to view alerts
         */
        get: operations["get_active_alerts_api_v1_monitoring_alerts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/alerts/{alert_id}/acknowledge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Acknowledge Alert
         * @description Acknowledge an alert
         *
         *     Args:
         *         alert_id: ID of the alert to acknowledge
         */
        post: operations["acknowledge_alert_api_v1_monitoring_alerts__alert_id__acknowledge_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/system/resources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get System Resources
         * @description Get current system resource usage
         *
         *     Returns CPU, memory, disk, and network statistics
         */
        get: operations["get_system_resources_api_v1_monitoring_system_resources_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/database/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Database Status
         * @description Get database connection and performance status
         */
        get: operations["get_database_status_api_v1_monitoring_database_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/cache/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Cache Status
         * @description Get Redis cache status and performance metrics
         */
        get: operations["get_cache_status_api_v1_monitoring_cache_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/services/external": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get External Services Status
         * @description Get status of external services (Kong, Keycloak, etc.)
         */
        get: operations["get_external_services_status_api_v1_monitoring_services_external_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/providers/llm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Llm Providers Status
         * @description Get status of LLM providers (Ollama, OpenAI, etc.)
         */
        get: operations["get_llm_providers_status_api_v1_monitoring_providers_llm_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/performance/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Performance Summary
         * @description Get performance summary with key metrics
         *
         *     Requires authentication to view performance data
         */
        get: operations["get_performance_summary_api_v1_monitoring_performance_summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/monitoring/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Dashboard Stats
         * @description Get aggregated dashboard statistics
         *
         *     Returns counts for Agents, Tools, and Workflows
         */
        get: operations["get_dashboard_stats_api_v1_monitoring_stats_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guardrails/validate/input": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Validate Input
         * @description Run the input guardrails (rule pre-filter + classifier) on a piece of text.
         */
        post: operations["validate_input_api_v1_guardrails_validate_input_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guardrails/validate/output": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Validate Output
         * @description Run the output guardrails on a piece of text.
         */
        post: operations["validate_output_api_v1_guardrails_validate_output_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guardrails/violations/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Violation Stats
         * @description Counts of guardrail decisions that blocked or redacted content.
         */
        get: operations["get_violation_stats_api_v1_guardrails_violations_stats_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/guardrails/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Guardrails Status
         * @description Which classifiers and policy version agent runs are checked against.
         */
        get: operations["guardrails_status_api_v1_guardrails_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tool-approvals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Tool Approvals
         * @description Tool calls and workflow steps waiting for, or past, a decision. Newest first.
         */
        get: operations["list_tool_approvals_api_v1_tool_approvals_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tool-approvals/{approval_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Tool Approval */
        get: operations["get_tool_approval_api_v1_tool_approvals__approval_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tool-approvals/{approval_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Approve Tool Call
         * @description Run the call, or pass the workflow step, and let the paused run continue.
         *
         *     A step that asks for input (``kind`` is ``workflow_input``) takes the answers in
         *     ``values``, by field name. A field left out keeps its default; answers that don't
         *     fit the fields give a 422 and the step keeps waiting.
         */
        post: operations["approve_tool_call_api_v1_tool_approvals__approval_id__approve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/tool-approvals/{approval_id}/reject": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reject Tool Call
         * @description Don't run the call; the run continues and the model is told it was rejected.
         *
         *     A rejected workflow step stops the workflow, or continues it with the decision
         *     in its output when the step is set to ``on_reject: continue``.
         */
        post: operations["reject_tool_call_api_v1_tool_approvals__approval_id__reject_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Prometheus Metrics
         * @description Get Prometheus metrics
         */
        get: operations["get_prometheus_metrics_metrics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Root
         * @description Root endpoint for health check.
         */
        get: operations["root__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Health Check
         * @description Health check endpoint.
         */
        get: operations["health_check_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** APIKeyCreateResponse */
        APIKeyCreateResponse: {
            api_key: components["schemas"]["APIKeyResponse"];
            /** Key */
            key: string;
        };
        /** APIKeyListResponse */
        APIKeyListResponse: {
            /** Api Keys */
            api_keys: components["schemas"]["APIKeyResponse"][];
            /** Total Count */
            total_count: number;
            /** Skip */
            skip: number;
            /** Limit */
            limit: number;
        };
        /** APIKeyRequest */
        APIKeyRequest: {
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /** Permissions */
            permissions?: string[] | null;
            /** Expires At */
            expires_at?: string | null;
        };
        /** APIKeyResponse */
        APIKeyResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /** Key Prefix */
            key_prefix: string;
            /** Permissions */
            permissions: string[];
            /** Is Active */
            is_active: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Last Used At */
            last_used_at?: string | null;
            /** Expires At */
            expires_at?: string | null;
        };
        /** APIKeyUpdateRequest */
        APIKeyUpdateRequest: {
            /** Name */
            name?: string | null;
            /** Description */
            description?: string | null;
            /** Permissions */
            permissions?: string[] | null;
        };
        /** APIKeyUsageResponse */
        APIKeyUsageResponse: {
            /** Api Key Id */
            api_key_id: string;
            /** Name */
            name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Last Used At */
            last_used_at?: string | null;
            /** Total Requests */
            total_requests: number;
            /** Requests Today */
            requests_today: number;
            /** Requests This Month */
            requests_this_month: number;
            /** Error Rate */
            error_rate: number;
            /** Avg Response Time Ms */
            avg_response_time_ms: number;
        };
        /**
         * ActiveExecutionResponse
         * @description Response model for active execution.
         */
        ActiveExecutionResponse: {
            /**
             * Execution Id
             * Format: uuid
             * @description Execution identifier
             */
            execution_id: string;
            /**
             * Agent Id
             * Format: uuid
             * @description Agent identifier
             */
            agent_id: string;
            /**
             * Status
             * @description Current status
             */
            status: string;
            /**
             * Started At
             * Format: date-time
             * @description Start timestamp
             */
            started_at: string;
            /**
             * Progress
             * @description Progress information
             */
            progress?: Record<string, any> | null;
        };
        /**
         * AgentConfig
         * @description Configuration for an agent.
         */
        AgentConfig: {
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /** Model */
            model: string;
            /**
             * Temperature
             * @default 0.7
             */
            temperature?: number;
            /**
             * Max Tokens
             * @default 1000
             */
            max_tokens?: number;
            /** Top P */
            top_p?: number | null;
            /** Top K */
            top_k?: number | null;
            /** Stop Sequences */
            stop_sequences?: string[] | null;
            /** System Prompt */
            system_prompt?: string | null;
            /**
             * Tools
             * @default []
             */
            tools?: string[];
            llm_provider?: components["schemas"]["shared__models__agent__LLMProvider"] | null;
            /**
             * Mcp Servers
             * @default []
             */
            mcp_servers?: string[] | null;
            /**
             * Memory Enabled
             * @default false
             */
            memory_enabled?: boolean;
            /**
             * Guardrails Enabled
             * @default false
             */
            guardrails_enabled?: boolean;
            /**
             * Use Standard Response Format
             * @default false
             */
            use_standard_response_format?: boolean;
            /** Success Criteria */
            success_criteria?: string | null;
            /** Failure Criteria */
            failure_criteria?: string | null;
            /** Output Schema */
            output_schema?: Record<string, any> | null;
            /** Output Schema Name */
            output_schema_name?: string | null;
        };
        /** AgentCreateRequest */
        AgentCreateRequest: {
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /** @default conversational */
            type?: components["schemas"]["AgentType"];
            status?: components["schemas"]["AgentStatus"] | null;
            /** Config */
            config?: Record<string, any>;
            /** System Prompt */
            system_prompt?: string | null;
            /** Llm Config */
            llm_config?: Record<string, any> | null;
            /** Available Tools */
            available_tools?: string[] | null;
            /** Capabilities */
            capabilities?: string[] | null;
            /** Tags */
            tags?: string[] | null;
        };
        /** AgentDeploymentRequest */
        AgentDeploymentRequest: {
            /** Name */
            name: string;
            /**
             * Environment
             * @default development
             */
            environment?: string;
            /** Config */
            config?: Record<string, any> | null;
            /** Resource Limits */
            resource_limits?: Record<string, any> | null;
        };
        /** AgentDeploymentResponse */
        AgentDeploymentResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Agent Id
             * Format: uuid
             */
            agent_id: string;
            /** Name */
            name: string;
            /** Environment */
            environment: string;
            /** Status */
            status: string;
            /** Config */
            config: Record<string, any> | null;
            /** Resource Limits */
            resource_limits?: Record<string, any> | null;
            /** Deployed At */
            deployed_at?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AgentExecutionRequest */
        AgentExecutionRequest: {
            /** Input Data */
            input_data: Record<string, any>;
            /** Deployment Id */
            deployment_id?: string | null;
            /** Session Id */
            session_id?: string | null;
        };
        /** AgentExecutionResponse */
        AgentExecutionResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Agent Id
             * Format: uuid
             */
            agent_id: string;
            /** Deployment Id */
            deployment_id: string | null;
            /** Session Id */
            session_id: string | null;
            /** Input Data */
            input_data: Record<string, any> | null;
            /** Output Data */
            output_data: Record<string, any> | null;
            /** Status */
            status: string;
            /** Error Message */
            error_message: string | null;
            /** Tokens Used */
            tokens_used: number | null;
            /** Execution Time Ms */
            execution_time_ms?: number | null;
            /** Cost */
            cost?: number | null;
            /** Started At */
            started_at?: string | null;
            /** Completed At */
            completed_at?: string | null;
        };
        /** AgentMemoryClearResponse */
        AgentMemoryClearResponse: {
            /** Deleted */
            deleted: number;
        };
        /** AgentMemoryListResponse */
        AgentMemoryListResponse: {
            /** Items */
            items: components["schemas"]["AgentMemoryResponse"][];
            /** Total */
            total: number;
            /** Limit */
            limit: number;
            /** Offset */
            offset: number;
        };
        /** AgentMemoryRequest */
        AgentMemoryRequest: {
            /** Content */
            content: string;
            /**
             * Memory Type
             * @default conversation
             */
            memory_type?: string;
            /** Session Id */
            session_id?: string | null;
            /** Metadata */
            metadata?: Record<string, any> | null;
            /** Importance Score */
            importance_score?: number | null;
        };
        /** AgentMemoryResponse */
        AgentMemoryResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Agent Id
             * Format: uuid
             */
            agent_id: string;
            /** Session Id */
            session_id?: string | null;
            /** Memory Type */
            memory_type: string;
            /** Content */
            content: string;
            /** Metadata */
            metadata?: Record<string, any> | null;
            /** Importance Score */
            importance_score?: number | null;
            /**
             * Access Count
             * @default 0
             */
            access_count?: number;
            /** Last Accessed At */
            last_accessed_at?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** AgentResponse */
        AgentResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Type */
            type: string;
            /** Status */
            status: string;
            /** Version */
            version: string;
            /** Config */
            config: Record<string, any>;
            /** System Prompt */
            system_prompt?: string | null;
            /** Llm Config */
            llm_config?: Record<string, any> | null;
            /** Available Tools */
            available_tools?: string[] | null;
            /** Capabilities */
            capabilities?: string[] | null;
            /** Tags */
            tags?: string[] | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /** AgentRoleAssignRequest */
        AgentRoleAssignRequest: {
            /**
             * Role Id
             * Format: uuid
             */
            role_id: string;
            /** Access Type */
            access_type: string;
        };
        /** AgentRoleResponse */
        AgentRoleResponse: {
            /**
             * Role Id
             * Format: uuid
             */
            role_id: string;
            /** Role Name */
            role_name: string;
            /** Access Type */
            access_type: string;
        };
        /** AgentStatisticsResponse */
        AgentStatisticsResponse: {
            /**
             * Agent Id
             * Format: uuid
             */
            agent_id: string;
            /** Total Executions */
            total_executions: number;
            /** Successful Executions */
            successful_executions: number;
            /** Failed Executions */
            failed_executions: number;
            /** Success Rate */
            success_rate: number;
            /** Avg Execution Time Ms */
            avg_execution_time_ms: number;
            /** Total Tokens Used */
            total_tokens_used: number;
            /** Total Cost */
            total_cost: number;
            /** Total Memories */
            total_memories: number;
            /** Total Memory Size Bytes */
            total_memory_size_bytes: number;
        };
        /**
         * AgentStatus
         * @enum {string}
         */
        AgentStatus: "draft" | "active" | "inactive" | "archived" | "error";
        /** AgentTemplate */
        AgentTemplate: {
            /** Id */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string;
            agent_type: components["schemas"]["AgentType"];
            default_config: components["schemas"]["AgentConfig"];
        };
        /**
         * AgentType
         * @enum {string}
         */
        AgentType: "conversational" | "task" | "router" | "coordinator" | "chatbot" | "content_generation" | "data_analysis" | "custom";
        /** AgentUpdateRequest */
        AgentUpdateRequest: {
            /** Name */
            name?: string | null;
            /** Description */
            description?: string | null;
            status?: components["schemas"]["AgentStatus"] | null;
            /** Config */
            config?: Record<string, any> | null;
            /** System Prompt */
            system_prompt?: string | null;
            /** Llm Config */
            llm_config?: Record<string, any> | null;
            /** Available Tools */
            available_tools?: string[] | null;
            /** Capabilities */
            capabilities?: string[] | null;
            /** Tags */
            tags?: string[] | null;
        };
        /**
         * ApprovalKind
         * @enum {string}
         */
        ApprovalKind: "tool_call" | "workflow_step" | "workflow_input";
        /**
         * AuditEventType
         * @enum {string}
         */
        AuditEventType: "user_login" | "user_login_failed" | "user_logout" | "user_created" | "agent_created" | "agent_updated" | "agent_deleted" | "agent_executed" | "agent_execution_failed" | "workflow_created" | "workflow_updated" | "workflow_deleted" | "workflow_executed" | "workflow_execution_failed" | "tool_created" | "tool_updated" | "tool_deleted" | "tool_executed" | "tool_approval_requested" | "tool_approval_decided" | "mcp_server_connected" | "mcp_server_disconnected" | "mcp_call_made" | "data_accessed" | "data_exported" | "data_imported" | "access_denied" | "security_violation" | "guardrail_triggered" | "guardrail_checked" | "suspicious_activity" | "role_created" | "role_updated" | "role_deleted" | "role_assigned" | "permission_granted" | "system_started" | "configuration_changed";
        /** AuditLogCreateRequest */
        AuditLogCreateRequest: {
            event_type: components["schemas"]["AuditEventType"];
            /** Action */
            action: string;
            /** Message */
            message: string;
            /** @default success */
            outcome?: components["schemas"]["AuditOutcome"];
            /** @default low */
            severity?: components["schemas"]["AuditSeverity"];
            /** Resource Type */
            resource_type?: string | null;
            /** Resource Id */
            resource_id?: string | null;
            /** Resource Name */
            resource_name?: string | null;
            /** Details */
            details?: Record<string, any> | null;
            /** Request Data */
            request_data?: Record<string, any> | null;
            /** Response Data */
            response_data?: Record<string, any> | null;
            /** Error Code */
            error_code?: string | null;
            /** Error Message */
            error_message?: string | null;
            /** Compliance Tags */
            compliance_tags?: string[] | null;
            /** Correlation Id */
            correlation_id?: string | null;
        };
        /**
         * AuditLogListResponse
         * @description Response model for audit log list.
         */
        AuditLogListResponse: {
            /**
             * Logs
             * @description List of audit logs
             */
            logs: components["schemas"]["AuditLogResponse"][];
            /**
             * Total
             * @description Total number of logs
             */
            total: number;
            /**
             * Page
             * @description Current page
             */
            page: number;
            /**
             * Size
             * @description Page size
             */
            size: number;
            /**
             * Total Pages
             * @description Total number of pages
             */
            total_pages: number;
        };
        /** AuditLogResponse */
        AuditLogResponse: {
            /** Id */
            id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            event_type: components["schemas"]["AuditEventType"];
            /** Event Id */
            event_id: string;
            /** Correlation Id */
            correlation_id: string;
            /**
             * Timestamp
             * Format: date-time
             */
            timestamp: string;
            /** User Id */
            user_id?: string | null;
            /** Username */
            username?: string | null;
            /** Session Id */
            session_id?: string | null;
            /** Source Ip */
            source_ip?: string | null;
            /** User Agent */
            user_agent?: string | null;
            /** Source Service */
            source_service?: string | null;
            /** Resource Type */
            resource_type?: string | null;
            /** Resource Id */
            resource_id?: string | null;
            /** Resource Name */
            resource_name?: string | null;
            /** Action */
            action: string;
            outcome: components["schemas"]["AuditOutcome"];
            severity: components["schemas"]["AuditSeverity"];
            /** Message */
            message?: string | null;
            /** Details */
            details?: Record<string, any> | null;
            /** Error Code */
            error_code?: string | null;
            /** Error Message */
            error_message?: string | null;
            /** Compliance Tags */
            compliance_tags?: string[] | null;
        };
        /**
         * AuditOutcome
         * @enum {string}
         */
        AuditOutcome: "success" | "failure" | "partial";
        /**
         * AuditSeverity
         * @enum {string}
         */
        AuditSeverity: "critical" | "high" | "medium" | "low";
        /** AuditStatistics */
        AuditStatistics: {
            /** Total Events */
            total_events: number;
            /** Events By Type */
            events_by_type: {
                [key: string]: number;
            };
            /** Events By Outcome */
            events_by_outcome: {
                [key: string]: number;
            };
            /** Events By Severity */
            events_by_severity: {
                [key: string]: number;
            };
            /** Top Users */
            top_users: Record<string, any>[];
            /** Top Resources */
            top_resources: Record<string, any>[];
            /** Security Events */
            security_events: number;
            /** Failed Events */
            failed_events: number;
        };
        /** Body_test_vision_model_api_v1_llm_models_test_vision_post */
        Body_test_vision_model_api_v1_llm_models_test_vision_post: {
            /** Model Id */
            model_id: string;
            /** Prompt */
            prompt: string;
            /** System Prompt */
            system_prompt?: string;
            /**
             * Image
             * Format: binary
             */
            image: string;
        };
        /** Body_upload_pdf_source_api_v1_rag_sources_pdf_post */
        Body_upload_pdf_source_api_v1_rag_sources_pdf_post: {
            /**
             * File
             * Format: binary
             */
            file: string;
            /** Name */
            name?: string | null;
            /**
             * Is Public
             * @default false
             */
            is_public?: boolean;
        };
        /**
         * ChainCreateRequest
         * @description Request schema for creating a new chain.
         */
        ChainCreateRequest: {
            /**
             * Name
             * @description Chain name
             */
            name: string;
            /**
             * Description
             * @description Chain description
             */
            description?: string | null;
            /**
             * Category
             * @description Chain category
             */
            category?: string | null;
            /**
             * Tags
             * @description Tags for categorization
             */
            tags?: string[];
            /**
             * Nodes
             * @description Chain nodes
             */
            nodes?: components["schemas"]["ChainNodeSchema"][];
            /**
             * Edges
             * @description Chain edges
             */
            edges?: components["schemas"]["ChainEdgeSchema"][];
            /**
             * Input Schema
             * @description JSON schema for inputs
             */
            input_schema?: Record<string, any> | null;
            /**
             * Output Schema
             * @description JSON schema for outputs
             */
            output_schema?: Record<string, any> | null;
            /**
             * @description Chain status
             * @default draft
             */
            status?: components["schemas"]["ChainStatus"];
            /**
             * Metadata
             * @description Additional metadata
             */
            metadata?: Record<string, any>;
            /**
             * Max Cost Usd
             * @description Cost budget in USD for one run of the whole workflow; null means no budget
             */
            max_cost_usd?: number | null;
        };
        /**
         * ChainEdgeResponse
         * @description Response schema for a chain edge with database fields.
         */
        ChainEdgeResponse: {
            /**
             * Edge Id
             * @description Unique identifier within the chain
             */
            edge_id: string;
            /**
             * Source Node Id
             * @description Source node ID
             */
            source_node_id: string;
            /**
             * Target Node Id
             * @description Target node ID
             */
            target_node_id: string;
            /**
             * Condition
             * @description Conditional routing logic
             */
            condition?: Record<string, any> | null;
            /**
             * Label
             * @description Display label for the edge
             */
            label?: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Chain Id
             * Format: uuid
             */
            chain_id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ChainEdgeSchema
         * @description Schema for a chain edge (connection between nodes).
         */
        ChainEdgeSchema: {
            /**
             * Edge Id
             * @description Unique identifier within the chain
             */
            edge_id: string;
            /**
             * Source Node Id
             * @description Source node ID
             */
            source_node_id: string;
            /**
             * Target Node Id
             * @description Target node ID
             */
            target_node_id: string;
            /**
             * Condition
             * @description Conditional routing logic
             */
            condition?: Record<string, any> | null;
            /**
             * Label
             * @description Display label for the edge
             */
            label?: string | null;
        };
        /**
         * ChainExecuteRequest
         * @description Request schema for executing a chain.
         */
        ChainExecuteRequest: {
            /**
             * Input Data
             * @description Input data for the chain
             */
            input_data: Record<string, any>;
            /**
             * Execution Name
             * @description Name for this execution
             */
            execution_name?: string | null;
            /**
             * Variables
             * @description Initial variables
             */
            variables?: Record<string, any> | null;
            /**
             * Correlation Id
             * @description Correlation ID for tracking
             */
            correlation_id?: string | null;
            /**
             * Model Override
             * @description Model for all agents of this run: llm_provider, model_name, fallback_model, temperature, max_tokens. Other keys, such as budgets, are refused
             */
            model_override?: Record<string, any> | null;
        };
        /**
         * ChainExecutionListResponse
         * @description Response schema for listing executions (lighter version).
         */
        ChainExecutionListResponse: {
            /**
             * Tokens Used
             * @description Tokens used by the run's agent nodes
             */
            tokens_used?: number | null;
            /**
             * Cost
             * @description Cost of the run's agent nodes (USD); null if any model has no known price
             */
            cost?: number | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Chain Id
             * Format: uuid
             */
            chain_id: string;
            /** Execution Name */
            execution_name: string | null;
            /** Status */
            status: string;
            /** Started At */
            started_at: string | null;
            /** Completed At */
            completed_at: string | null;
            /** Duration Seconds */
            duration_seconds: number | null;
            /** Error Message */
            error_message: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /**
         * ChainExecutionLogResponse
         * @description Response schema for execution logs.
         */
        ChainExecutionLogResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Execution Id
             * Format: uuid
             */
            execution_id: string;
            /** Node Id */
            node_id: string | null;
            /** Event Type */
            event_type: string;
            /** Message */
            message: string;
            /** Level */
            level: string;
            /**
             * Timestamp
             * Format: date-time
             */
            timestamp: string;
            /** Log Metadata */
            log_metadata?: Record<string, any>;
        };
        /**
         * ChainExecutionResponse
         * @description Response schema for chain execution.
         */
        ChainExecutionResponse: {
            /**
             * Tokens Used
             * @description Tokens used by the run's agent nodes
             */
            tokens_used?: number | null;
            /**
             * Cost
             * @description Cost of the run's agent nodes (USD); null if any model has no known price
             */
            cost?: number | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Chain Id
             * Format: uuid
             */
            chain_id: string;
            /** Execution Name */
            execution_name: string | null;
            /** Status */
            status: string;
            /** Input Data */
            input_data: Record<string, any>;
            /** Output Data */
            output_data: Record<string, any> | null;
            /** Variables */
            variables: Record<string, any>;
            /** Node Results */
            node_results: Record<string, any>;
            /** Started At */
            started_at: string | null;
            /** Completed At */
            completed_at: string | null;
            /** Duration Seconds */
            duration_seconds: number | null;
            /** Current Node Id */
            current_node_id: string | null;
            /** Completed Nodes */
            completed_nodes: string[];
            /** Active Edges */
            active_edges?: string[];
            /** Edge Results */
            edge_results?: Record<string, any> | null;
            /** Error Message */
            error_message: string | null;
            /** Error Details */
            error_details: Record<string, any> | null;
            /** Correlation Id */
            correlation_id: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ChainExecutionStatus
         * @description Execution status values.
         * @enum {string}
         */
        ChainExecutionStatus: "pending" | "running" | "completed" | "failed" | "cancelled" | "paused" | "blocked" | "awaiting_approval";
        /**
         * ChainExecutionStatusResponse
         * @description Quick status response for execution.
         */
        ChainExecutionStatusResponse: {
            /**
             * Execution Id
             * Format: uuid
             */
            execution_id: string;
            status: components["schemas"]["ChainExecutionStatus"];
            /** Current Node Id */
            current_node_id: string | null;
            /** Completed Nodes */
            completed_nodes: string[];
            /** Active Edges */
            active_edges?: string[];
            /**
             * Node States
             * @description Status of each node (pending, running, completed, failed, blocked, awaiting_approval, rejected, skipped)
             */
            node_states?: {
                [key: string]: string;
            } | null;
            /**
             * Pending Approvals
             * @description Tool calls and approval steps the run waits for when status is awaiting_approval (id, kind, tool_name, instructions, arguments, expires_at)
             */
            pending_approvals?: Record<string, any>[];
            /**
             * Progress Percentage
             * @default 0
             */
            progress_percentage?: number;
            /** Error Message */
            error_message: string | null;
        };
        /**
         * ChainListResponse
         * @description Response schema for listing chains (lighter version).
         */
        ChainListResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Status */
            status: string;
            /** Version */
            version: string;
            /** Category */
            category: string | null;
            /** Tags */
            tags: string[];
            /**
             * Node Count
             * @description Number of nodes in the chain
             * @default 0
             */
            node_count?: number;
            /** Execution Count */
            execution_count: number;
            /** Last Executed At */
            last_executed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ChainNodeResponse
         * @description Response schema for a chain node with database fields.
         */
        ChainNodeResponse: {
            /**
             * Node Id
             * @description Unique identifier within the chain
             */
            node_id: string;
            /** @description Type of node */
            node_type: components["schemas"]["ChainNodeType"];
            /**
             * Agent Id
             * @description Agent ID if node type is AGENT
             */
            agent_id?: string | null;
            /**
             * Label
             * @description Display label for the node
             */
            label: string;
            /**
             * Position X
             * @description X position on canvas
             * @default 0
             */
            position_x?: number;
            /**
             * Position Y
             * @description Y position on canvas
             * @default 0
             */
            position_y?: number;
            /**
             * Config
             * @description Node-specific configuration
             */
            config?: Record<string, any>;
            /**
             * Order Index
             * @description Execution order hint
             * @default 0
             */
            order_index?: number;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Chain Id
             * Format: uuid
             */
            chain_id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ChainNodeSchema
         * @description Schema for a chain node.
         */
        ChainNodeSchema: {
            /**
             * Node Id
             * @description Unique identifier within the chain
             */
            node_id: string;
            /** @description Type of node */
            node_type: components["schemas"]["ChainNodeType"];
            /**
             * Agent Id
             * @description Agent ID if node type is AGENT
             */
            agent_id?: string | null;
            /**
             * Label
             * @description Display label for the node
             */
            label: string;
            /**
             * Position X
             * @description X position on canvas
             * @default 0
             */
            position_x?: number;
            /**
             * Position Y
             * @description Y position on canvas
             * @default 0
             */
            position_y?: number;
            /**
             * Config
             * @description Node-specific configuration
             */
            config?: Record<string, any>;
            /**
             * Order Index
             * @description Execution order hint
             * @default 0
             */
            order_index?: number;
        };
        /**
         * ChainNodeType
         * @description Types of nodes in a chain.
         * @enum {string}
         */
        ChainNodeType: "agent" | "condition" | "aggregator" | "parallel_split" | "parallel_join" | "start" | "end" | "approval" | "input";
        /**
         * ChainResponse
         * @description Response schema for a chain.
         */
        ChainResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Status */
            status: string;
            /** Version */
            version: string;
            /** Category */
            category: string | null;
            /** Tags */
            tags: string[];
            /** Nodes */
            nodes: components["schemas"]["ChainNodeResponse"][];
            /** Edges */
            edges: components["schemas"]["ChainEdgeResponse"][];
            /** Input Schema */
            input_schema: Record<string, any> | null;
            /** Output Schema */
            output_schema: Record<string, any> | null;
            /** Execution Count */
            execution_count: number;
            /** Last Executed At */
            last_executed_at: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Chain Metadata */
            chain_metadata?: Record<string, any>;
            /**
             * Max Cost Usd
             * @description Cost budget in USD for one run of the whole workflow
             */
            max_cost_usd?: number | null;
        };
        /**
         * ChainRestoreRequest
         * @description Request schema for restoring a deleted workflow.
         */
        ChainRestoreRequest: {
            /**
             * Restore Agents
             * @description Also restore the deleted agents it uses; needs agent.manage
             * @default false
             */
            restore_agents?: boolean;
        };
        /**
         * ChainRestoreResponse
         * @description Response schema for a restored workflow.
         */
        ChainRestoreResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Restored Agents */
            restored_agents: components["schemas"]["ChainRestoredAgent"][];
        };
        /**
         * ChainRestoredAgent
         * @description An agent that was restored with its workflow.
         */
        ChainRestoredAgent: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Renamed From
             * @description The agent's name before, when another agent has that name now
             */
            renamed_from?: string | null;
        };
        /**
         * ChainStatus
         * @description Status values for chains.
         * @enum {string}
         */
        ChainStatus: "draft" | "active" | "archived";
        /**
         * ChainUpdateRequest
         * @description Request schema for updating a chain.
         */
        ChainUpdateRequest: {
            /**
             * Name
             * @description Chain name
             */
            name?: string | null;
            /**
             * Description
             * @description Chain description
             */
            description?: string | null;
            /**
             * Category
             * @description Chain category
             */
            category?: string | null;
            /**
             * Tags
             * @description Tags for categorization
             */
            tags?: string[] | null;
            /**
             * Nodes
             * @description Chain nodes
             */
            nodes?: components["schemas"]["ChainNodeSchema"][] | null;
            /**
             * Edges
             * @description Chain edges
             */
            edges?: components["schemas"]["ChainEdgeSchema"][] | null;
            /**
             * Input Schema
             * @description JSON schema for inputs
             */
            input_schema?: Record<string, any> | null;
            /**
             * Output Schema
             * @description JSON schema for outputs
             */
            output_schema?: Record<string, any> | null;
            /** @description Chain status */
            status?: components["schemas"]["ChainStatus"] | null;
            /**
             * Metadata
             * @description Additional metadata
             */
            metadata?: Record<string, any> | null;
            /**
             * Max Cost Usd
             * @description Cost budget in USD for one run of the whole workflow; null means no budget
             */
            max_cost_usd?: number | null;
        };
        /**
         * ChainValidationResult
         * @description Result of chain validation.
         */
        ChainValidationResult: {
            /** Is Valid */
            is_valid: boolean;
            /** Errors */
            errors?: string[];
            /** Warnings */
            warnings?: string[];
            /** Details */
            details?: Record<string, any>;
        };
        /** ChatMessageCreate */
        ChatMessageCreate: {
            role: components["schemas"]["MessageRole"];
            /** Content */
            content: string;
            /** Message Metadata */
            message_metadata?: Record<string, any> | null;
        };
        /** ChatMessageResponse */
        ChatMessageResponse: {
            role: components["schemas"]["MessageRole"];
            /** Content */
            content: string;
            /** Message Metadata */
            message_metadata?: Record<string, any> | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Session Id
             * Format: uuid
             */
            session_id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Execution Id */
            execution_id?: string | null;
        };
        /** ChatSessionCreate */
        ChatSessionCreate: {
            /** Title */
            title?: string | null;
            /**
             * Chain Id
             * Format: uuid
             */
            chain_id: string;
            /** Session Metadata */
            session_metadata?: Record<string, any> | null;
        };
        /** ChatSessionResponse */
        ChatSessionResponse: {
            /** Title */
            title?: string | null;
            /**
             * Chain Id
             * Format: uuid
             */
            chain_id: string;
            /** Metadata */
            metadata?: Record<string, any> | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * User Id
             * Format: uuid
             */
            user_id: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Updated At */
            updated_at?: string | null;
            /**
             * Messages
             * @default []
             */
            messages?: components["schemas"]["ChatMessageResponse"][];
        };
        /** ComplianceReport */
        ComplianceReport: {
            /** Report Id */
            report_id: string;
            /**
             * Generated At
             * Format: date-time
             */
            generated_at: string;
            /**
             * Period Start
             * Format: date-time
             */
            period_start: string;
            /**
             * Period End
             * Format: date-time
             */
            period_end: string;
            /** Total Events */
            total_events: number;
            /** User Activities */
            user_activities: {
                [key: string]: number;
            };
            /** Resource Access */
            resource_access: {
                [key: string]: number;
            };
            /** Security Incidents */
            security_incidents: Record<string, any>[];
            /** Policy Violations */
            policy_violations: Record<string, any>[];
            /** Data Access Events */
            data_access_events: number;
            /** Data Export Events */
            data_export_events: number;
            /** Failed Login Attempts */
            failed_login_attempts: number;
            /** Privilege Escalations */
            privilege_escalations: number;
        };
        /**
         * DeletedAgentRef
         * @description A deleted agent that a deleted workflow uses.
         */
        DeletedAgentRef: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
        };
        /** DeletedAgentResponse */
        DeletedAgentResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Type */
            type: string;
            /**
             * Deleted At
             * Format: date-time
             */
            deleted_at: string;
        };
        /**
         * DeletedChainDetailResponse
         * @description A deleted workflow with its steps, to read its past runs.
         */
        DeletedChainDetailResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Execution Count */
            execution_count: number;
            /** Last Executed At */
            last_executed_at: string | null;
            /**
             * Deleted At
             * Format: date-time
             */
            deleted_at: string;
            /**
             * Deleted Agents
             * @description Agents it uses that are deleted too, and have to be restored with it
             */
            deleted_agents: components["schemas"]["DeletedAgentRef"][];
            /** Nodes */
            nodes: components["schemas"]["ChainNodeResponse"][];
        };
        /**
         * DeletedChainResponse
         * @description A deleted workflow.
         */
        DeletedChainResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Execution Count */
            execution_count: number;
            /** Last Executed At */
            last_executed_at: string | null;
            /**
             * Deleted At
             * Format: date-time
             */
            deleted_at: string;
            /**
             * Deleted Agents
             * @description Agents it uses that are deleted too, and have to be restored with it
             */
            deleted_agents: components["schemas"]["DeletedAgentRef"][];
        };
        /**
         * ExecuteAgentRequest
         * @description Request model for executing an agent.
         */
        ExecuteAgentRequest: {
            /**
             * Input Data
             * @description Input data for agent execution
             */
            input_data: Record<string, any>;
            /**
             * Session Id
             * @description Session ID for conversation continuity
             */
            session_id?: string | null;
            /**
             * Timeout Seconds
             * @description Execution timeout in seconds
             * @default 300
             */
            timeout_seconds?: number;
        };
        /**
         * ExecuteAgentResponse
         * @description Response model for agent execution.
         */
        ExecuteAgentResponse: {
            /**
             * Execution Id
             * @description Unique execution identifier
             */
            execution_id: string;
            /**
             * Agent Id
             * @description Agent identifier
             */
            agent_id: string;
            /**
             * Status
             * @description Current execution status
             */
            status: string;
            /**
             * Message
             * @description Status message
             */
            message: string;
        };
        /**
         * ExecutionStatus
         * @description Agent execution status values.
         * @enum {string}
         */
        ExecutionStatus: "pending" | "running" | "completed" | "failed" | "cancelled" | "timeout" | "blocked" | "awaiting_approval";
        /**
         * ExecutionStatusResponse
         * @description Response model for execution status.
         */
        ExecutionStatusResponse: {
            /**
             * Execution Id
             * Format: uuid
             * @description Execution identifier
             */
            execution_id: string;
            /**
             * Agent Id
             * Format: uuid
             * @description Agent identifier
             */
            agent_id: string;
            /**
             * Status
             * @description Current status
             */
            status: string;
            /**
             * Output Data
             * @description Execution output data
             */
            output_data?: Record<string, any> | null;
            /**
             * Started At
             * @description Start timestamp
             */
            started_at?: string | null;
            /**
             * Completed At
             * @description Completion timestamp
             */
            completed_at?: string | null;
            /**
             * Execution Time Ms
             * @description Execution time in milliseconds
             */
            execution_time_ms?: number | null;
            /**
             * Tokens Used
             * @description Tokens consumed
             */
            tokens_used?: number | null;
            /**
             * Cost
             * @description Execution cost
             */
            cost?: number | null;
            /**
             * Error Message
             * @description Error message if failed
             */
            error_message?: string | null;
            /**
             * Is Active
             * @description Whether execution is currently active
             */
            is_active: boolean;
            /**
             * Progress
             * @description Execution progress information
             */
            progress?: Record<string, any> | null;
        };
        /**
         * GuardrailDecisionResponse
         * @description One guardrail check of a run.
         */
        GuardrailDecisionResponse: {
            /**
             * Checked At
             * Format: date-time
             */
            checked_at: string;
            /**
             * Stage
             * @description input, context or output
             */
            stage: string;
            /**
             * Label
             * @description What was checked, e.g. user_message or tool_result:search[0]
             * @default
             */
            label?: string;
            /**
             * Action
             * @description allow, redact or block. A blocked context item is dropped and the run goes on, unless failed_closed is true
             */
            action: string;
            /** Categories */
            categories?: string[];
            /**
             * Failed Closed
             * @description The check itself failed, which stops the run
             * @default false
             */
            failed_closed?: boolean;
            /** Duration Ms */
            duration_ms?: number | null;
            /** Policy Version */
            policy_version?: string | null;
            /** Providers */
            providers?: components["schemas"]["GuardrailProviderVerdict"][];
            /**
             * Node Id
             * @description Workflow step, for workflow runs
             */
            node_id?: string | null;
        };
        /**
         * GuardrailProviderVerdict
         * @description One provider's verdict. Its reason can quote the checked text, so it stays in the audit log.
         */
        GuardrailProviderVerdict: {
            /**
             * Provider
             * @description Provider, e.g. rules or llama_guard
             */
            provider: string;
            /**
             * Action
             * @description allow, redact or block
             */
            action: string;
            /**
             * Error
             * @description The provider failed, so it blocked
             * @default false
             */
            error?: boolean;
        };
        /** GuardrailsStatusResponse */
        GuardrailsStatusResponse: {
            /** Classifier */
            classifier: string;
            /** Injection Classifier */
            injection_classifier: string;
            /** Policy Version */
            policy_version: string;
            /** Pii Mode */
            pii_mode: string;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /**
         * IntegrityVerificationResponse
         * @description Response model for integrity verification.
         */
        IntegrityVerificationResponse: {
            /**
             * Verification Id
             * @description Verification ID
             */
            verification_id: string;
            /**
             * Verified At
             * @description Verification timestamp
             */
            verified_at: string;
            /**
             * Total Records
             * @description Total records verified
             */
            total_records: number;
            /**
             * Verified Records
             * @description Successfully verified records
             */
            verified_records: number;
            /**
             * Corrupted Records
             * @description Corrupted records found
             */
            corrupted_records: number;
            /**
             * Missing Checksums
             * @description Records missing checksums
             */
            missing_checksums: number;
            /**
             * Corrupted Entries
             * @description Details of corrupted entries
             */
            corrupted_entries: Record<string, any>[];
        };
        /**
         * LLMModelCreate
         * @description Schema for creating a new LLM model.
         */
        LLMModelCreate: {
            /**
             * Name
             * @description LLM model name
             */
            name: string;
            /** @description LLM provider */
            provider: components["schemas"]["LLMProvider-Input"];
            /**
             * Api Base
             * @description API base URL for the model
             */
            api_base?: string | null;
            /**
             * Description
             * @description Model description
             */
            description?: string | null;
            /**
             * Is Default
             * @description Whether this is the default model
             * @default false
             */
            is_default?: boolean;
            /**
             * Config
             * @description Model configuration
             */
            config?: Record<string, any>;
            /**
             * Api Key
             * @description API key for the model
             */
            api_key?: string | null;
        };
        /**
         * LLMModelResponse
         * @description Schema for LLM model API responses.
         *
         *     The API key is write-only: responses never include it, only whether one
         *     is stored.
         */
        LLMModelResponse: {
            /**
             * Name
             * @description LLM model name
             */
            name: string;
            /** @description LLM provider */
            provider: components["schemas"]["shared__models__llm_model__LLMProvider"];
            /**
             * Api Base
             * @description API base URL for the model
             */
            api_base?: string | null;
            /**
             * Description
             * @description Model description
             */
            description?: string | null;
            /**
             * Is Default
             * @description Whether this is the default model
             * @default false
             */
            is_default?: boolean;
            /**
             * Config
             * @description Model configuration
             */
            config?: Record<string, any>;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Has Api Key
             * @description Whether an API key is stored for this model
             * @default false
             */
            has_api_key?: boolean;
        };
        /**
         * LLMModelTestRequest
         * @description Schema for testing an LLM model.
         */
        LLMModelTestRequest: {
            /**
             * Model Id
             * Format: uuid
             * @description ID of the LLM model to test
             */
            model_id: string;
            /**
             * Prompt
             * @description Sample prompt to send to the model
             */
            prompt: string;
            /**
             * System Prompt
             * @description Optional system prompt for the model
             */
            system_prompt?: string | null;
        };
        /**
         * LLMModelUpdate
         * @description Schema for updating LLM model information.
         */
        LLMModelUpdate: {
            /** Name */
            name?: string | null;
            provider?: components["schemas"]["LLMProvider-Input"] | null;
            /** Api Base */
            api_base?: string | null;
            /**
             * Api Key
             * @description API key for the model
             */
            api_key?: string | null;
            /** Description */
            description?: string | null;
            /** Is Default */
            is_default?: boolean | null;
            /** Config */
            config?: Record<string, any> | null;
        };
        /**
         * LLMProvider
         * @enum {string}
         */
        "LLMProvider-Input": "openai" | "anthropic" | "vertex_ai" | "google" | "ollama" | "huggingface";
        /** MCPOAuthAuthorizeResponse */
        MCPOAuthAuthorizeResponse: {
            /** Authorization Url */
            authorization_url: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
        };
        /**
         * MCPOAuthCallbackRequest
         * @description The query parameters the authorization server sent to the redirect URI.
         */
        MCPOAuthCallbackRequest: {
            /** State */
            state: string;
            /** Code */
            code?: string | null;
            /** Iss */
            iss?: string | null;
            /** Error */
            error?: string | null;
            /** Error Description */
            error_description?: string | null;
        };
        /**
         * MCPOAuthStatus
         * @description What the API says about a server's OAuth state. No secrets.
         */
        MCPOAuthStatus: {
            /**
             * Authorized
             * @default false
             */
            authorized?: boolean;
            /** Authorized At */
            authorized_at?: string | null;
            /** Expires At */
            expires_at?: string | null;
            /**
             * Refreshable
             * @default false
             */
            refreshable?: boolean;
            /** Scope */
            scope?: string | null;
            /** Issuer */
            issuer?: string | null;
            /** Registration */
            registration?: string | null;
        };
        /** MCPServerRequest */
        MCPServerRequest: {
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /** Base Url */
            base_url: string;
            /**
             * Version
             * @default 1.0.0
             */
            version?: string | null;
            /**
             * Auth Config
             * @default {}
             */
            auth_config?: Record<string, any> | null;
            /**
             * Env Vars
             * @default {}
             */
            env_vars?: {
                [key: string]: string;
            } | null;
            /**
             * Protocol
             * @default streamable-http
             */
            protocol?: string | null;
        };
        /** MCPServerResponse */
        MCPServerResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Base Url */
            base_url: string;
            /** Version */
            version: string;
            status: components["schemas"]["MCPServerStatus"];
            /** Protocol */
            protocol: string;
            /** Capabilities */
            capabilities: string[];
            /**
             * Resources
             * @default []
             */
            resources?: Record<string, any>[];
            /**
             * Prompts
             * @default []
             */
            prompts?: Record<string, any>[];
            /**
             * Server Info
             * @default {}
             */
            server_info?: Record<string, any>;
            /**
             * Env Vars
             * @default {}
             */
            env_vars?: {
                [key: string]: string;
            };
            /**
             * Auth Config
             * @default {}
             */
            auth_config?: Record<string, any>;
            /** Last Connected At */
            last_connected_at: string | null;
            /** Last Error */
            last_error?: string | null;
            /** Error Count */
            error_count: number;
            /**
             * Tool Count
             * @default 0
             */
            tool_count?: number | null;
            oauth?: components["schemas"]["MCPOAuthStatus"] | null;
            /** Created At */
            created_at?: string | null;
            /** Updated At */
            updated_at?: string | null;
        };
        /**
         * MCPServerStatus
         * @enum {string}
         */
        MCPServerStatus: "connected" | "disconnected" | "error" | "maintenance" | "authorization_required";
        /**
         * MCPServerUpdateRequest
         * @description PUT body: every field optional; omitted fields keep their value.
         */
        MCPServerUpdateRequest: {
            /** Name */
            name?: string | null;
            /** Description */
            description?: string | null;
            /** Base Url */
            base_url?: string | null;
            /**
             * Version
             * @default 1.0.0
             */
            version?: string | null;
            /**
             * Auth Config
             * @default {}
             */
            auth_config?: Record<string, any> | null;
            /**
             * Env Vars
             * @default {}
             */
            env_vars?: {
                [key: string]: string;
            } | null;
            /**
             * Protocol
             * @default streamable-http
             */
            protocol?: string | null;
        };
        /**
         * MessageRole
         * @enum {string}
         */
        MessageRole: "user" | "assistant" | "system";
        /**
         * ModelRetirementResponse
         * @description A model in use that its provider shuts down. Calls to it fail from shutdown_date on.
         */
        ModelRetirementResponse: {
            /** Provider */
            provider: string;
            /**
             * Model
             * @description Model name, in lower case
             */
            model: string;
            /**
             * Shutdown Date
             * Format: date
             */
            shutdown_date: string;
            /**
             * Is Shut Down
             * @description Whether the shutdown date has passed
             */
            is_shut_down: boolean;
            /**
             * Replacement
             * @description The model the provider recommends instead
             */
            replacement: string;
            /**
             * Replacement Configured
             * @description Whether the replacement is on the LLM Models page
             */
            replacement_configured: boolean;
            /**
             * Configured
             * @description Whether the retiring model is on the LLM Models page
             * @default false
             */
            configured?: boolean;
            /** Used By */
            used_by?: components["schemas"]["ModelUsage"][];
        };
        /**
         * ModelUsage
         * @description An agent or a workflow step that is set to use a model.
         */
        ModelUsage: {
            /**
             * Type
             * @enum {string}
             */
            type: "agent" | "workflow";
            /**
             * Id
             * Format: uuid
             * @description ID of the agent or workflow
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Step
             * @description The workflow step that sets the model itself
             */
            step?: string | null;
            /**
             * Role
             * @description Whether it is the main or the fallback model
             * @enum {string}
             */
            role: "model" | "fallback";
        };
        /**
         * MyPermissionsResponse
         * @description The current user's roles and effective permissions.
         */
        MyPermissionsResponse: {
            /**
             * Is System Admin
             * @description Passes every permission check
             */
            is_system_admin: boolean;
            /**
             * Roles
             * @description Role names
             */
            roles?: string[];
            /**
             * Permissions
             * @description Permission names, e.g. agent.view
             */
            permissions?: string[];
        };
        /**
         * PasswordChange
         * @description Schema for password change request.
         */
        PasswordChange: {
            /**
             * Old Password
             * @description Current password
             */
            old_password: string;
            /**
             * New Password
             * @description New password
             */
            new_password: string;
        };
        /**
         * PasswordReset
         * @description Schema for password reset request.
         */
        PasswordReset: {
            /**
             * Email
             * Format: email
             * @description User email address
             */
            email: string;
            /**
             * New Password
             * @description New password
             */
            new_password: string;
        };
        /**
         * PermissionResponse
         * @description Schema for permission API responses.
         */
        PermissionResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Resource */
            resource: string;
            /** Action */
            action: string;
            /** Description */
            description?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** PromptRefinementRequest */
        PromptRefinementRequest: {
            /** Original Prompt */
            original_prompt: string;
            /** Agent Type */
            agent_type?: string | null;
            /** Llm Model Id */
            llm_model_id?: string | null;
        };
        /** PromptRefinementResponse */
        PromptRefinementResponse: {
            /** Refined Prompt */
            refined_prompt: string;
            /** Improvements */
            improvements: string[];
            /** Confidence */
            confidence: number;
        };
        /** QueryRequest */
        QueryRequest: {
            /** Query */
            query: string;
            /**
             * Limit
             * @default 5
             */
            limit?: number;
        };
        /** RAGSourceCreateRequest */
        RAGSourceCreateRequest: {
            /** Name */
            name: string;
            /**
             * Url
             * Format: uri
             */
            url: string;
            /**
             * Is Public
             * @default false
             */
            is_public?: boolean;
        };
        /** RAGSourceResponse */
        RAGSourceResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            source_type: components["schemas"]["RAGSourceType"];
            /** Content Source */
            content_source: string;
            status: components["schemas"]["RAGStatus"];
            /**
             * Owner Id
             * Format: uuid
             */
            owner_id: string;
            /** Is Public */
            is_public: boolean;
            /** Processing Metadata */
            processing_metadata?: Record<string, any> | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * RAGSourceType
         * @enum {string}
         */
        RAGSourceType: "website" | "pdf" | "text";
        /**
         * RAGStatus
         * @enum {string}
         */
        RAGStatus: "pending" | "processing" | "completed" | "failed";
        /**
         * RefreshTokenRequest
         * @description Body of POST /auth/refresh.
         */
        RefreshTokenRequest: {
            /**
             * Refresh Token
             * @description Refresh token from login
             */
            refresh_token: string;
        };
        /** RestoredAgentResponse */
        RestoredAgentResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Renamed From
             * @description The agent's name before, when another agent has that name now
             */
            renamed_from?: string | null;
        };
        /**
         * RoleCreate
         * @description Schema for creating a new role.
         */
        RoleCreate: {
            /**
             * Name
             * @description Role name
             */
            name: string;
            /**
             * Description
             * @description Role description
             */
            description: string;
            /**
             * Permissions
             * @description List of permission names
             */
            permissions?: string[] | null;
        };
        /** RoleDetailResponse */
        RoleDetailResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Display Name */
            display_name?: string | null;
            /** Description */
            description?: string | null;
            /** Permission Level */
            permission_level?: number | null;
            /** Is System Role */
            is_system_role: boolean;
            /**
             * Permissions
             * @default []
             */
            permissions?: components["schemas"]["RolePermissionResponse"][];
        };
        /** RolePermissionResponse */
        RolePermissionResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /** Resource */
            resource: string;
            /** Action */
            action: string;
        };
        /**
         * RoleResponse
         * @description Schema for role API responses.
         */
        RoleResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Display Name */
            display_name?: string | null;
            /** Description */
            description?: string | null;
            /** Permission Level */
            permission_level?: number | null;
            /**
             * Is System Role
             * @default false
             */
            is_system_role?: boolean;
            /** Permissions */
            permissions?: components["schemas"]["PermissionResponse"][];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * RoleUpdate
         * @description Schema for updating a role.
         */
        RoleUpdate: {
            /**
             * Name
             * @description Role name
             */
            name?: string | null;
            /**
             * Description
             * @description Role description
             */
            description?: string | null;
            /**
             * Permissions
             * @description List of permission names
             */
            permissions?: string[] | null;
        };
        /**
         * RunGuardrailsResponse
         * @description The guardrail checks of one run, in the order they ran.
         */
        RunGuardrailsResponse: {
            /** Decisions */
            decisions: components["schemas"]["GuardrailDecisionResponse"][];
        };
        /**
         * StepInputField
         * @description One question of an input step.
         */
        StepInputField: {
            /**
             * Name
             * @description Key of the answer in the step's output. A key of the incoming data makes the field edit that value
             */
            name: string;
            /**
             * Label
             * @description What the person sees; the name when empty
             */
            label?: string | null;
            /** @default text */
            type?: components["schemas"]["StepInputFieldType"];
            /**
             * Required
             * @default false
             */
            required?: boolean;
            /**
             * Options
             * @description Choices of a select field
             */
            options?: string[];
            /**
             * Default
             * @description Value the form starts with
             */
            default?: boolean | number | string | null;
        };
        /**
         * StepInputFieldType
         * @enum {string}
         */
        StepInputFieldType: "text" | "multiline" | "number" | "boolean" | "select";
        /**
         * SystemStatusResponse
         * @description Response model for system status.
         */
        SystemStatusResponse: {
            /**
             * Total Active Executions
             * @description Total active executions
             */
            total_active_executions: number;
            /**
             * Monitoring Enabled
             * @description Whether monitoring is enabled
             */
            monitoring_enabled: boolean;
        };
        /**
         * TemplateConfigRequest
         * @description Request model for applying template configuration.
         */
        TemplateConfigRequest: {
            /**
             * Template Id
             * @description Template identifier
             */
            template_id: string;
            /**
             * Overrides
             * @description Configuration overrides
             */
            overrides?: Record<string, any> | null;
        };
        /**
         * TemplateConfigResponse
         * @description Response model for template configuration.
         */
        TemplateConfigResponse: {
            /**
             * Template Id
             * @description Template identifier
             */
            template_id: string;
            /** @description Resolved configuration */
            config: components["schemas"]["AgentConfig"];
        };
        /**
         * TemplateValidationRequest
         * @description Request model for template validation.
         */
        TemplateValidationRequest: {
            /**
             * Template Id
             * @description Template identifier
             */
            template_id: string;
            /**
             * Config
             * @description Configuration to validate
             */
            config: Record<string, any>;
        };
        /**
         * TemplateValidationResponse
         * @description Response model for template validation.
         */
        TemplateValidationResponse: {
            /**
             * Is Valid
             * @description Whether configuration is valid
             */
            is_valid: boolean;
            /**
             * Errors
             * @description Validation errors
             */
            errors?: string[];
        };
        /**
         * TokenResponse
         * @description Schema for authentication token response.
         */
        TokenResponse: {
            /**
             * Access Token
             * @description JWT access token
             */
            access_token: string;
            /**
             * Refresh Token
             * @description JWT refresh token
             */
            refresh_token: string;
            /**
             * Token Type
             * @description Token type
             * @default bearer
             */
            token_type?: string;
            /**
             * Expires In
             * @description Token expiration time in seconds
             */
            expires_in: number;
        };
        /**
         * ToolApprovalDecision
         * @description Body of approve and reject.
         */
        ToolApprovalDecision: {
            /** Reason */
            reason?: string | null;
            /**
             * Values
             * @description Answers to an input step, by field name. Only used when approving one
             */
            values?: Record<string, any> | null;
        };
        /** ToolApprovalListResponse */
        ToolApprovalListResponse: {
            /** Items */
            items: components["schemas"]["ToolApprovalResponse"][];
            /** Total */
            total: number;
        };
        /** ToolApprovalResponse */
        ToolApprovalResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            status: components["schemas"]["ToolApprovalStatus"];
            /** @default tool_call */
            kind?: components["schemas"]["ApprovalKind"];
            /**
             * Instructions
             * @description What to check (workflow steps only)
             */
            instructions?: string | null;
            /** Tool Id */
            tool_id?: string | null;
            /**
             * Tool Name
             * @description The tool, or the step's label for a workflow step
             */
            tool_name: string;
            /**
             * Arguments
             * @description The call's arguments, or the data a workflow step shows the reviewer
             * @default {}
             */
            arguments?: Record<string, any>;
            /** Agent Id */
            agent_id?: string | null;
            /** Agent Name */
            agent_name?: string | null;
            /** Agent Execution Id */
            agent_execution_id?: string | null;
            /** Chain Execution Id */
            chain_execution_id?: string | null;
            /** Chain Name */
            chain_name?: string | null;
            /** Chain Node Id */
            chain_node_id?: string | null;
            /** Requested By */
            requested_by?: string | null;
            /** Requested By Email */
            requested_by_email?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Expires At */
            expires_at?: string | null;
            /** Decided By */
            decided_by?: string | null;
            /** Decided By Email */
            decided_by_email?: string | null;
            /** Decided At */
            decided_at?: string | null;
            /** Decision Reason */
            decision_reason?: string | null;
            /** Resumed At */
            resumed_at?: string | null;
            /** Executed At */
            executed_at?: string | null;
            /**
             * Input Fields
             * @description What an input step asks for
             */
            input_fields?: components["schemas"]["StepInputField"][] | null;
            /**
             * Input Values
             * @description The answers given to an input step
             */
            input_values?: Record<string, any> | null;
        };
        /**
         * ToolApprovalStatus
         * @enum {string}
         */
        ToolApprovalStatus: "pending" | "approved" | "rejected" | "expired";
        /** ToolDiscoveryResponse */
        ToolDiscoveryResponse: {
            /** Available Tools */
            available_tools: components["schemas"]["ToolResponse"][];
            /** Categories */
            categories: string[];
            /** Capabilities */
            capabilities: string[];
        };
        /** ToolExecutionRequest */
        ToolExecutionRequest: {
            /** Tool Id */
            tool_id?: string | null;
            /** Inputs */
            inputs: Record<string, any>;
            /** Context */
            context?: Record<string, any> | null;
            /** Timeout Override */
            timeout_override?: number | null;
        };
        /** ToolExecutionResponse */
        ToolExecutionResponse: {
            /** Tool Id */
            tool_id: string;
            /** Execution Id */
            execution_id: string;
            /** Status */
            status: string;
            /** Outputs */
            outputs?: Record<string, any> | null;
            /** Error */
            error?: string | null;
            /** Execution Time */
            execution_time?: number | null;
            /** Started At */
            started_at?: string | null;
            /** Completed At */
            completed_at?: string | null;
        };
        /** ToolRequest */
        ToolRequest: {
            /** Name */
            name: string;
            /** Description */
            description?: string | null;
            /**
             * Version
             * @default 1.0.0
             */
            version?: string | null;
            /** @default custom */
            tool_type?: components["schemas"]["ToolType"];
            /** Code */
            code?: string | null;
            /**
             * Entry Point
             * @default execute
             */
            entry_point?: string | null;
            /**
             * Input Schema
             * @default {}
             */
            input_schema?: Record<string, any> | null;
            /**
             * Output Schema
             * @default {}
             */
            output_schema?: Record<string, any> | null;
            /** Category */
            category?: string | null;
            /**
             * Tags
             * @default []
             */
            tags?: string[] | null;
            /**
             * Capabilities
             * @default []
             */
            capabilities?: string[] | null;
            /**
             * Timeout Seconds
             * @default 30
             */
            timeout_seconds?: number | null;
            /**
             * Requires Approval
             * @default false
             */
            requires_approval?: boolean;
            /**
             * Network Access
             * @default false
             */
            network_access?: boolean;
            /** Allowed Hosts */
            allowed_hosts?: string[];
            /** Secrets */
            secrets?: {
                [key: string]: string | null;
            } | null;
        };
        /** ToolResponse */
        ToolResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Description */
            description: string | null;
            /** Version */
            version: string;
            tool_type: components["schemas"]["ToolType"];
            status: components["schemas"]["ToolStatus"];
            /** Code */
            code?: string | null;
            /** Entry Point */
            entry_point?: string | null;
            /** Timeout Seconds */
            timeout_seconds?: number | null;
            /** Input Schema */
            input_schema: Record<string, any>;
            /** Output Schema */
            output_schema: Record<string, any>;
            /** Category */
            category: string | null;
            /** Tags */
            tags: string[];
            /** Capabilities */
            capabilities: string[];
            /** Usage Count */
            usage_count: number;
            /** Last Used At */
            last_used_at: string | null;
            /** Average Execution Time */
            average_execution_time: number | null;
            /** Last Validated At */
            last_validated_at: string | null;
            /** Validation Errors */
            validation_errors: string[];
            /**
             * Requires Approval
             * @default false
             */
            requires_approval?: boolean;
            /**
             * Network Access
             * @default false
             */
            network_access?: boolean;
            /**
             * Allowed Hosts
             * @default []
             */
            allowed_hosts?: string[];
            /**
             * Secret Names
             * @default []
             */
            secret_names?: string[];
            /** Mcp Server Id */
            mcp_server_id?: string | null;
            /** Mcp Tool Name */
            mcp_tool_name?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * ToolStatus
         * @enum {string}
         */
        ToolStatus: "draft" | "active" | "inactive" | "error" | "archived";
        /**
         * ToolType
         * @enum {string}
         */
        ToolType: "custom" | "mcp_server";
        /**
         * ToolUpdateRequest
         * @description Partial update: only the fields sent are changed.
         */
        ToolUpdateRequest: {
            /** Name */
            name?: string | null;
            /** Description */
            description?: string | null;
            /** Version */
            version?: string | null;
            tool_type?: components["schemas"]["ToolType"] | null;
            status?: components["schemas"]["ToolStatus"] | null;
            /** Code */
            code?: string | null;
            /** Entry Point */
            entry_point?: string | null;
            /** Input Schema */
            input_schema?: Record<string, any> | null;
            /** Output Schema */
            output_schema?: Record<string, any> | null;
            /** Category */
            category?: string | null;
            /** Tags */
            tags?: string[] | null;
            /** Capabilities */
            capabilities?: string[] | null;
            /** Timeout Seconds */
            timeout_seconds?: number | null;
            /** Requires Approval */
            requires_approval?: boolean | null;
            /** Network Access */
            network_access?: boolean | null;
            /** Allowed Hosts */
            allowed_hosts?: string[] | null;
            /** Secrets */
            secrets?: {
                [key: string]: string | null;
            } | null;
        };
        /**
         * UserCreate
         * @description Schema for admin user creation.
         */
        UserCreate: {
            /**
             * Email
             * Format: email
             * @description User email address
             */
            email: string;
            /**
             * Password
             * @description User password (minimum 8 characters)
             */
            password: string;
            /**
             * Full Name
             * @description User full name
             */
            full_name: string;
            /**
             * Status
             * @description User status (active, inactive, suspended)
             * @default active
             */
            status?: string | null;
            /**
             * Role Ids
             * @description List of role IDs to assign
             */
            role_ids?: string[] | null;
        };
        /**
         * UserDetailResponse
         * @description Schema for detailed user API responses including roles.
         */
        UserDetailResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Email */
            email: string;
            /** Username */
            username: string;
            /** Full Name */
            full_name: string;
            /** Avatar Url */
            avatar_url?: string | null;
            /** Status */
            status: string;
            /** Is Active */
            is_active: boolean;
            /** Is System Admin */
            is_system_admin: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Last Login At */
            last_login_at?: string | null;
            /**
             * Roles
             * @description User's assigned roles
             */
            roles?: components["schemas"]["RoleResponse"][];
        };
        /**
         * UserLogin
         * @description Schema for user login.
         */
        UserLogin: {
            /**
             * Email
             * Format: email
             * @description User email address
             */
            email: string;
            /**
             * Password
             * @description User password
             */
            password: string;
        };
        /**
         * UserRegister
         * @description Schema for user registration.
         */
        UserRegister: {
            /**
             * Email
             * Format: email
             * @description User email address
             */
            email: string;
            /**
             * Password
             * @description User password (minimum 8 characters)
             */
            password: string;
            /**
             * Full Name
             * @description User full name
             */
            full_name: string;
        };
        /**
         * UserResponse
         * @description Schema for user API responses.
         */
        UserResponse: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Email */
            email: string;
            /** Full Name */
            full_name: string;
            /** Avatar Url */
            avatar_url?: string | null;
            /** Status */
            status?: string | null;
            /** Is Active */
            is_active: boolean;
            /** Is System Admin */
            is_system_admin: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            /** Last Login At */
            last_login_at?: string | null;
        };
        /**
         * UserUpdate
         * @description Schema for updating user profile.
         */
        UserUpdate: {
            /**
             * Full Name
             * @description User full name
             */
            full_name?: string | null;
            /**
             * Avatar Url
             * @description User avatar URL
             */
            avatar_url?: string | null;
        };
        /**
         * UserUpdateAdmin
         * @description Schema for admin user updates.
         */
        UserUpdateAdmin: {
            /**
             * Full Name
             * @description User full name
             */
            full_name?: string | null;
            /**
             * Email
             * @description User email address
             */
            email?: string | null;
            /**
             * Status
             * @description User status (active, inactive, suspended)
             */
            status?: string | null;
            /**
             * Is Active
             * @description User active flag
             */
            is_active?: boolean | null;
            /**
             * Role Ids
             * @description List of role IDs to assign
             */
            role_ids?: string[] | null;
        };
        /** ValidateContentRequest */
        ValidateContentRequest: {
            /**
             * Content
             * @description Content to validate
             */
            content: string;
            /**
             * Agent Id
             * @description Agent ID if applicable
             */
            agent_id?: string | null;
            /**
             * Session Id
             * @description Session ID if applicable
             */
            session_id?: string | null;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** ValidationResultResponse */
        ValidationResultResponse: {
            /** Is Valid */
            is_valid: boolean;
            /** Violations */
            violations: string[];
            /** Violation Types */
            violation_types: string[];
            /** Risk Score */
            risk_score: number;
            /** Risk Level */
            risk_level: string;
            /** Sanitized Content */
            sanitized_content: string | null;
            /** Confidence */
            confidence: number;
            /** Processing Time Ms */
            processing_time_ms: number;
            /** Metadata */
            metadata: Record<string, any>;
        };
        /** ViolationStatsResponse */
        ViolationStatsResponse: {
            /** Period */
            period: {
                [key: string]: string;
            };
            /** Total Violations */
            total_violations: number;
            /** Critical Violations */
            critical_violations: number;
            /** High Violations */
            high_violations: number;
            /** Medium Violations */
            medium_violations: number;
        };
        /** WorkflowRoleAssignRequest */
        WorkflowRoleAssignRequest: {
            /**
             * Role Id
             * Format: uuid
             */
            role_id: string;
            /** Access Type */
            access_type: string;
        };
        /**
         * LLMProvider
         * @enum {string}
         */
        shared__models__agent__LLMProvider: "openai" | "anthropic" | "vertex_ai" | "google" | "ollama" | "huggingface" | "mock";
        /**
         * LLMProvider
         * @enum {string}
         */
        shared__models__llm_model__LLMProvider: "openai" | "anthropic" | "vertex_ai" | "google" | "ollama" | "huggingface";
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    register_user_api_v1_auth_register_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserRegister"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    login_user_api_v1_auth_login_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserLogin"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    refresh_token_api_v1_auth_refresh_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RefreshTokenRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TokenResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_current_user_profile_api_v1_auth_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"];
                };
            };
        };
    };
    update_user_profile_api_v1_auth_me_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_my_permissions_api_v1_auth_me_permissions_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MyPermissionsResponse"];
                };
            };
        };
    };
    change_password_api_v1_auth_change_password_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PasswordChange"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reset_password_api_v1_auth_reset_password_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PasswordReset"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    logout_user_api_v1_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_users_api_v1_auth_users_get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_user_admin_api_v1_auth_users_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_user_api_v1_auth_users__user_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_user_admin_api_v1_auth_users__user_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["UserUpdateAdmin"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["UserDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_user_api_v1_auth_users__user_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_roles_api_v1_auth_roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RoleResponse"][];
                };
            };
        };
    };
    create_role_api_v1_auth_roles_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RoleResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_user_roles_api_v1_auth_users__user_id__roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RoleResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    assign_role_to_user_api_v1_auth_users__user_id__roles__role_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_role_from_user_api_v1_auth_users__user_id__roles__role_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                user_id: string;
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_role_api_v1_auth_roles__role_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RoleDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_role_api_v1_auth_roles__role_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RoleUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RoleResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_role_api_v1_auth_roles__role_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_permissions_api_v1_auth_permissions_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PermissionResponse"][];
                };
            };
        };
    };
    oauth_client_metadata_api_v1_mcp_oauth_client_metadata_json_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_roles_api_v1_auth_roles__get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RoleDetailResponse"][];
                };
            };
        };
    };
    list_workflow_roles_api_v1_workflows__workflow_id__roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                workflow_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    assign_workflow_role_api_v1_workflows__workflow_id__roles_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                workflow_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["WorkflowRoleAssignRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_workflow_role_api_v1_workflows__workflow_id__roles__role_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                workflow_id: string;
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_api_keys_api_v1_api_keys__get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["APIKeyListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_api_key_api_v1_api_keys__post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["APIKeyRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["APIKeyCreateResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_api_key_api_v1_api_keys__api_key_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                api_key_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["APIKeyResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_api_key_api_v1_api_keys__api_key_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                api_key_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["APIKeyUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["APIKeyResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revoke_api_key_api_v1_api_keys__api_key_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                api_key_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_api_key_usage_api_v1_api_keys__api_key_id__usage_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                api_key_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["APIKeyUsageResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_all_api_keys_api_v1_api_keys_admin_all_get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
                /** @description Filter by user ID */
                user_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["APIKeyListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cleanup_expired_api_keys_api_v1_api_keys_admin_cleanup_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_agents_api_v1_agents_get: {
        parameters: {
            query?: {
                agent_type?: components["schemas"]["AgentType"] | null;
                status_filter?: components["schemas"]["AgentStatus"] | null;
                tags?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_agent_api_v1_agents_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgentCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_deleted_agents_api_v1_agents_deleted_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeletedAgentResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_agent_api_v1_agents__agent_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_agent_api_v1_agents__agent_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgentUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_agent_api_v1_agents__agent_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Workflows use the agent */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    activate_agent_api_v1_agents__agent_id__activate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    deactivate_agent_api_v1_agents__agent_id__deactivate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restore_agent_api_v1_agents__agent_id__restore_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RestoredAgentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_agent_statistics_api_v1_agents__agent_id__statistics_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentStatisticsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_deployments_api_v1_agents__agent_id__deployments_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentDeploymentResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_deployment_api_v1_agents__agent_id__deployments_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgentDeploymentRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentDeploymentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    deploy_agent_api_v1_agents_deployments__deployment_id__deploy_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                deployment_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    execute_agent_api_v1_agents__agent_id__execute_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgentExecutionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentExecutionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_executions_api_v1_agents__agent_id__executions_get: {
        parameters: {
            query?: {
                session_id?: string | null;
                status_filter?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentExecutionResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_memories_api_v1_agents__agent_id__memories_get: {
        parameters: {
            query?: {
                session_id?: string | null;
                memory_type?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentMemoryListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_memory_api_v1_agents__agent_id__memories_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgentMemoryRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentMemoryResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    clear_memories_api_v1_agents__agent_id__memories_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentMemoryClearResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_memory_api_v1_agents__agent_id__memories__memory_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
                memory_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_memory_api_v1_agents_memories__memory_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                memory_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentMemoryResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    refine_agent_prompt_api_v1_agents_refine_prompt_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PromptRefinementRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PromptRefinementResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_agent_roles_api_v1_agents__agent_id__roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentRoleResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    assign_role_to_agent_api_v1_agents__agent_id__roles_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AgentRoleAssignRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentRoleResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_role_from_agent_api_v1_agents__agent_id__roles__role_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    execute_agent_api_v1_agent_executor__agent_id__execute_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ExecuteAgentRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExecuteAgentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    stop_execution_api_v1_agent_executor_executions__execution_id__stop_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restart_execution_api_v1_agent_executor_executions__execution_id__restart_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExecuteAgentResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_execution_status_api_v1_agent_executor_executions__execution_id__status_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExecutionStatusResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_agent_run_guardrails_api_v1_agent_executor_executions__execution_id__guardrails_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunGuardrailsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_active_executions_api_v1_agent_executor_executions_active_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ActiveExecutionResponse"][];
                };
            };
        };
    };
    list_agent_executions_api_v1_agent_executor__agent_id__executions_get: {
        parameters: {
            query?: {
                status_filter?: components["schemas"]["ExecutionStatus"] | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExecutionStatusResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cleanup_stale_executions_api_v1_agent_executor_cleanup_post: {
        parameters: {
            query?: {
                max_age_hours?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_system_status_api_v1_agent_executor_system_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SystemStatusResponse"];
                };
            };
        };
    };
    executor_health_check_api_v1_agent_executor_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_tools_api_v1_tools_get: {
        parameters: {
            query?: {
                tool_type?: components["schemas"]["ToolType"] | null;
                status?: components["schemas"]["ToolStatus"] | null;
                category?: string | null;
                tags?: string[] | null;
                /** @description Only tools discovered on this MCP server */
                mcp_server_id?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_tool_api_v1_tools_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ToolRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tool_api_v1_tools__tool_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tool_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_tool_api_v1_tools__tool_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tool_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ToolUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_tool_api_v1_tools__tool_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tool_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    validate_tool_api_v1_tools__tool_id__validate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tool_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    execute_tool_api_v1_tools__tool_id__execute_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tool_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ToolExecutionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolExecutionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tool_templates_api_v1_tools_templates__get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": Record<string, any>[];
                };
            };
        };
    };
    discover_tools_api_v1_tools_discover__get: {
        parameters: {
            query?: {
                include_mcp?: boolean;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolDiscoveryResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_llm_models_api_v1_llm_models__get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LLMModelResponse"][];
                };
            };
        };
    };
    create_llm_model_api_v1_llm_models__post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LLMModelCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LLMModelResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_model_retirements_api_v1_llm_models_retirements_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ModelRetirementResponse"][];
                };
            };
        };
    };
    discover_ollama_models_api_v1_llm_models_discover_ollama_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": Record<string, any>[];
                };
            };
        };
    };
    test_llm_model_api_v1_llm_models_test_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LLMModelTestRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    test_vision_model_api_v1_llm_models_test_vision_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_test_vision_model_api_v1_llm_models_test_vision_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_test_status_api_v1_llm_models_test__job_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": Record<string, any>;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_llm_model_api_v1_llm_models__model_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LLMModelResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_llm_model_api_v1_llm_models__model_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LLMModelUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["LLMModelResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_llm_model_api_v1_llm_models__model_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                model_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_chains_api_v1_chains_get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
                status?: string | null;
                category?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainListResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_chain_api_v1_chains_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChainCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_deleted_chains_api_v1_chains_deleted_get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeletedChainResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_deleted_chain_api_v1_chains_deleted__chain_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DeletedChainDetailResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_chain_api_v1_chains__chain_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_chain_api_v1_chains__chain_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChainUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_chain_api_v1_chains__chain_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description The workflow has runs in progress */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restore_chain_api_v1_chains__chain_id__restore_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["ChainRestoreRequest"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainRestoreResponse"];
                };
            };
            /** @description Agents it uses are deleted too */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    validate_chain_api_v1_chains__chain_id__validate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainValidationResult"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    execute_chain_api_v1_chains__chain_id__execute_post: {
        parameters: {
            query?: never;
            header?: {
                "X-API-Key"?: string | null;
            };
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChainExecuteRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainExecutionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_chain_executions_api_v1_chains__chain_id__executions_get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
            };
            header?: never;
            path: {
                chain_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainExecutionListResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_execution_api_v1_chains_executions__execution_id__get: {
        parameters: {
            query?: {
                /** @description Response view format */
                view?: "detailed" | "simple";
            };
            header?: {
                "X-API-Key"?: string | null;
            };
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainExecutionResponse"] | Record<string, any>;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_execution_status_api_v1_chains_executions__execution_id__status_get: {
        parameters: {
            query?: never;
            header?: {
                "X-API-Key"?: string | null;
            };
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainExecutionStatusResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancel_execution_api_v1_chains_executions__execution_id__cancel_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_execution_logs_api_v1_chains_executions__execution_id__logs_get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
                level?: string | null;
            };
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChainExecutionLogResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_chain_run_guardrails_api_v1_chains_executions__execution_id__guardrails_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                execution_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RunGuardrailsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_sessions_api_v1_chat_sessions_get: {
        parameters: {
            query?: {
                skip?: number;
                limit?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatSessionResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_session_api_v1_chat_sessions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatSessionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatSessionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_session_api_v1_chat_sessions__session_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatSessionResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    send_message_api_v1_chat_sessions__session_id__messages_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                session_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatMessageCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ChatMessageResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_templates_api_v1_agent_templates__get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentTemplate"][];
                };
            };
        };
    };
    get_template_api_v1_agent_templates__template_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentTemplate"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_template_config_api_v1_agent_templates__template_id__config_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                template_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentConfig"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    apply_template_config_api_v1_agent_templates_apply_config_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TemplateConfigRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TemplateConfigResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    validate_template_config_api_v1_agent_templates_validate_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TemplateValidationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TemplateValidationResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_templates_by_type_api_v1_agent_templates_types__agent_type__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_type: components["schemas"]["AgentType"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AgentTemplate"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_logs_api_v1_audit_logs_get: {
        parameters: {
            query?: {
                /** @description Filter by event types */
                event_types?: components["schemas"]["AuditEventType"][] | null;
                /** @description Filter by user ID */
                user_id?: string | null;
                /** @description Filter by username */
                username?: string | null;
                /** @description Filter by resource type */
                resource_type?: string | null;
                /** @description Filter by resource ID */
                resource_id?: string | null;
                /** @description Filter by action */
                action?: string | null;
                /** @description Filter by outcome */
                outcome?: components["schemas"]["AuditOutcome"] | null;
                /** @description Filter by severity */
                severity?: components["schemas"]["AuditSeverity"] | null;
                /** @description Filter by source IP */
                source_ip?: string | null;
                /** @description Start date for time range */
                start_date?: string | null;
                /** @description End date for time range */
                end_date?: string | null;
                /** @description Filter by correlation ID */
                correlation_id?: string | null;
                /** @description Filter by compliance tags */
                compliance_tags?: string[] | null;
                /** @description Page number */
                page?: number;
                /** @description Items per page */
                size?: number;
                /** @description Sort field */
                sort_by?: string;
                /** @description Sort order: asc or desc */
                sort_order?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuditLogListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_audit_log_api_v1_audit_logs_post: {
        parameters: {
            query?: {
                source_ip?: string | null;
                user_agent?: string | null;
                session_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AuditLogCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_log_api_v1_audit_logs__event_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                event_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuditLogResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_statistics_api_v1_audit_statistics_get: {
        parameters: {
            query?: {
                /** @description Start date for statistics */
                start_date?: string | null;
                /** @description End date for statistics */
                end_date?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AuditStatistics"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    generate_compliance_report_api_v1_audit_reports_compliance_post: {
        parameters: {
            query: {
                start_date: string;
                end_date: string;
                report_type?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ComplianceReport"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_audit_logs_api_v1_audit_export_post: {
        parameters: {
            query?: {
                /** @description Export format: json, csv */
                format?: string;
                /** @description Filter by event types */
                event_types?: components["schemas"]["AuditEventType"][] | null;
                /** @description Filter by user ID */
                user_id?: string | null;
                /** @description Filter by username */
                username?: string | null;
                /** @description Filter by resource type */
                resource_type?: string | null;
                /** @description Filter by resource ID */
                resource_id?: string | null;
                /** @description Filter by action */
                action?: string | null;
                /** @description Filter by outcome */
                outcome?: components["schemas"]["AuditOutcome"] | null;
                /** @description Filter by severity */
                severity?: components["schemas"]["AuditSeverity"] | null;
                /** @description Filter by source IP */
                source_ip?: string | null;
                /** @description Start date for time range */
                start_date?: string | null;
                /** @description End date for time range */
                end_date?: string | null;
                /** @description Filter by correlation ID */
                correlation_id?: string | null;
                /** @description Filter by compliance tags */
                compliance_tags?: string[] | null;
                /** @description Page number */
                page?: number;
                /** @description Items per page */
                size?: number;
                /** @description Sort field */
                sort_by?: string;
                /** @description Sort order: asc or desc */
                sort_order?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    verify_audit_integrity_api_v1_audit_verify_integrity_post: {
        parameters: {
            query?: {
                /** @description Start date for verification */
                start_date?: string | null;
                /** @description End date for verification */
                end_date?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IntegrityVerificationResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    audit_health_check_api_v1_audit_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_mcp_servers_api_v1_mcp_servers__get: {
        parameters: {
            query?: {
                /** @description Filter by server status */
                status?: components["schemas"]["MCPServerStatus"] | null;
                /** @description Filter by category */
                category?: string | null;
                /** @description Maximum number of servers to return */
                limit?: number;
                /** @description Number of servers to skip */
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_mcp_server_api_v1_mcp_servers__post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPServerRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_mcp_server_api_v1_mcp_servers__server_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_mcp_server_api_v1_mcp_servers__server_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPServerUpdateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    delete_mcp_server_api_v1_mcp_servers__server_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    connect_to_server_api_v1_mcp_servers__server_id__connect_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    introspect_server_api_v1_mcp_servers__server_id__introspect_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    read_resource_api_v1_mcp_servers__server_id__resources_read_post: {
        parameters: {
            query: {
                /** @description URI of the resource to read */
                uri: string;
            };
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_prompt_api_v1_mcp_servers__server_id__prompts__prompt_name__get_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
                prompt_name: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": {
                    [key: string]: string;
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    oauth_callback_api_v1_mcp_servers_oauth_callback_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MCPOAuthCallbackRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    oauth_authorize_api_v1_mcp_servers__server_id__oauth_authorize_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPOAuthAuthorizeResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    oauth_revoke_api_v1_mcp_servers__server_id__oauth_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                server_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["MCPServerResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_supported_protocols_api_v1_mcp_servers_protocols__get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    discover_available_servers_api_v1_mcp_bridge_discover_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    check_bridge_health_api_v1_mcp_bridge_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    add_website_source_api_v1_rag_sources_website_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RAGSourceCreateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RAGSourceResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_pdf_source_api_v1_rag_sources_pdf_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_upload_pdf_source_api_v1_rag_sources_pdf_post"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RAGSourceResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_rag_sources_api_v1_rag_sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RAGSourceResponse"][];
                };
            };
        };
    };
    delete_rag_source_api_v1_rag_sources__source_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    query_rag_api_v1_rag_query_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["QueryRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_agent_sources_api_v1_rag_agents__agent_id__sources_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RAGSourceResponse"][];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    assign_source_api_v1_rag_agents__agent_id__sources__source_id__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_assignment_api_v1_rag_agents__agent_id__sources__source_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                agent_id: string;
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_source_roles_api_v1_rag_sources__source_id__roles_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    assign_role_to_source_api_v1_rag_sources__source_id__roles__role_id__post: {
        parameters: {
            query?: {
                access_type?: string;
            };
            header?: never;
            path: {
                source_id: string;
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    remove_role_from_source_api_v1_rag_sources__source_id__roles__role_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
                role_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_source_visibility_api_v1_rag_sources__source_id__visibility_patch: {
        parameters: {
            query: {
                is_public: boolean;
            };
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_health_status_api_v1_monitoring_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_component_health_api_v1_monitoring_health__component__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                component: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_metrics_api_v1_monitoring_metrics_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_metrics_history_api_v1_monitoring_metrics_history_get: {
        parameters: {
            query: {
                metric: string;
                start?: number;
                end?: number;
                step?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_active_alerts_api_v1_monitoring_alerts_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    acknowledge_alert_api_v1_monitoring_alerts__alert_id__acknowledge_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                alert_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_system_resources_api_v1_monitoring_system_resources_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_database_status_api_v1_monitoring_database_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_cache_status_api_v1_monitoring_cache_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_external_services_status_api_v1_monitoring_services_external_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_llm_providers_status_api_v1_monitoring_providers_llm_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_performance_summary_api_v1_monitoring_performance_summary_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_dashboard_stats_api_v1_monitoring_stats_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    validate_input_api_v1_guardrails_validate_input_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ValidateContentRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ValidationResultResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    validate_output_api_v1_guardrails_validate_output_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ValidateContentRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ValidationResultResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_violation_stats_api_v1_guardrails_violations_stats_get: {
        parameters: {
            query?: {
                start_date?: string | null;
                end_date?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ViolationStatsResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    guardrails_status_api_v1_guardrails_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GuardrailsStatusResponse"];
                };
            };
        };
    };
    list_tool_approvals_api_v1_tool_approvals_get: {
        parameters: {
            query?: {
                status?: components["schemas"]["ToolApprovalStatus"] | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolApprovalListResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tool_approval_api_v1_tool_approvals__approval_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolApprovalResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    approve_tool_call_api_v1_tool_approvals__approval_id__approve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["ToolApprovalDecision"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolApprovalResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reject_tool_call_api_v1_tool_approvals__approval_id__reject_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                approval_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["ToolApprovalDecision"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ToolApprovalResponse"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_prometheus_metrics_metrics_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    root__get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    health_check_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
}
