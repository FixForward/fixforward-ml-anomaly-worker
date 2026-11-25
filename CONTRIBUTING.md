# Contribution Guidelines

## 1. Branch Naming Convention

All development work must be performed in a separate branch. Do not commit directly to `main`.

Use the following naming conventions:

| Work Type | Branch Format | Example |
|---|---|---|
| New Feature | `feature/<task-id>-<description>` | `feature/K1.1-user-registration` |
| Bug Fix | `bugfix/<task-id>-<description>` | `bugfix/R1.2-jwt-validation` |
| Urgent Fix | `hotfix/<task-id>-<description>` | `hotfix/J1.1-security-fix` |

### Rules
- Always include the relevant task ID.
- Use lowercase letters for descriptions.
- Separate words with hyphens.
- Create branches from the latest `main` branch.
- Keep branch names short and descriptive.

## 2. Commit Message Convention

Use the format:

`type: short description`

Supported types:

- `feat`: New functionality
- `fix`: Bug fixes
- `docs`: Documentation changes
- `chore`: Maintenance and configuration
- `refactor`: Code restructuring
- `test`: Adding or updating tests

Examples:
- `feat: add user registration`
- `fix: resolve JWT validation issue`
- `docs: update contribution guidelines`
- `chore: configure Docker environment`

## 3. Pull Request Workflow

1. Create an Issue with the task ID and acceptance criteria.
2. Create a feature branch from the latest `main`.
3. Implement the changes and push the branch.
4. Open a Draft Pull Request.
5. Mark the PR ready for review when implementation is complete.
6. Request review from the other developer.
7. Resolve review comments.
8. Ensure required CI checks pass.
9. Merge only after approval and successful checks.
10. Verify integration and update the GitHub Project board.

## 4. Main Branch Policy

- Do not commit directly to `main`.
- All changes must go through Pull Requests.
- At least one approval from the other developer is required.
- Resolve all review comments before merging.
- Both developers must follow this policy manually while technical branch protection is unavailable.
