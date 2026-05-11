This stack configures Spacelift itself: AWS integrations and all stack definitions.

## Adding a new stack

1. Add the stack definition to `stacks.tf` in this directory.
2. Merge to main and deploy the spacelift stack — this creates an empty stack.
3. Add terraform code in the new stack's `project_root` directory in a follow-up PR.
