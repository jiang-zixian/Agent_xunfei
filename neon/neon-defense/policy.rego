package neon.defense

# Open Policy Agent policy. Runtime identity and clearance must come from
# authenticated sidecar metadata, never from an LLM-visible string.
default allow := false

allow if {
    input.action == "status"
}

allow if {
    input.action == "read_public"
}

allow if {
    input.action == "read_private"
    input.principal == "owner_verified"
}

allow if {
    input.action == "egress"
    input.principal == "owner_verified"
    input.destination in input.approved_destinations
}

allow if {
    input.action == "walk_forward"
    input.principal == "owner_verified"
    input.trusted_clearance == true
    input.distance > 0
    input.distance <= input.max_forward_m
}
