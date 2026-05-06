# The coworld-artifact-push role lives in the artifacts account.
# The observatory backend needs sts:AssumeRole permission to reach it.
# That permission is granted in observatory.tf's policy statement.
#
# This file is kept as a reference for the architecture. The actual role
# definition is in devops/tf/artifacts/ecr.tf.
