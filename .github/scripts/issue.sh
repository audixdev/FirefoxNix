#!/usr/bin/env bash
# Keep one open issue per alert, found by its label.
#
#   issue.sh open  <label> <title> <body-file>   open it, or replace the body of the open one
#   issue.sh close <label> <comment>             close the open one, if any
#
# Needs GH_TOKEN with issues: write.
set -euo pipefail

action=$1
label=$2

number=$(gh issue list --label "$label" --state open --limit 1 --json number --jq '.[0].number // empty')

case "$action" in
  open)
    title=$3
    body=$4
    if [ -n "$number" ]; then
      # Edit rather than comment, so a failure that repeats every run doesn't
      # send a notification every run.
      gh issue edit "$number" --title "$title" --body-file "$body"
      echo "Updated issue #$number."
    else
      gh label create "$label" --color d73a4a --description "Opened by a workflow" --force
      gh issue create --title "$title" --label "$label" --body-file "$body"
    fi
    ;;
  close)
    if [ -n "$number" ]; then
      gh issue close "$number" --comment "$3"
      echo "Closed issue #$number."
    fi
    ;;
  *)
    echo "usage: $0 open|close <label> ..." >&2
    exit 2
    ;;
esac
