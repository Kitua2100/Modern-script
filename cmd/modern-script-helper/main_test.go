package main

import "testing"

func TestResolveUIDRejectsRoot(t *testing.T) {
	if _, err := resolveUID("0"); err == nil {
		t.Fatal("root UID was accepted")
	}
}

func TestResolveUIDAcceptsNonRootNumericID(t *testing.T) {
	got, err := resolveUID("12345")
	if err != nil || got != 12345 {
		t.Fatalf("resolveUID returned %d, %v", got, err)
	}
}

func TestResolveGIDRejectsRootGroup(t *testing.T) {
	if _, err := resolveGID("0"); err == nil {
		t.Fatal("root GID was accepted")
	}
}

func TestResolveGIDAcceptsPositiveNumericID(t *testing.T) {
	got, err := resolveGID("12345")
	if err != nil || got != 12345 {
		t.Fatalf("resolveGID returned %d, %v", got, err)
	}
}
