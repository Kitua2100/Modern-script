package platform

import (
	"os"
	"path/filepath"
	"testing"
)

func TestParseSupportedDistributionMatrix(t *testing.T) {
	cases := []struct{ id, version string }{
		{"ubuntu", "22.04"},
		{"ubuntu", "24.04"},
		{"debian", "12"},
		{"debian", "13"},
	}
	for _, tc := range cases {
		t.Run(tc.id+"-"+tc.version, func(t *testing.T) {
			path := filepath.Join(t.TempDir(), "os-release")
			body := "ID=" + tc.id + "\nNAME=TestOS\nVERSION_ID=\"" + tc.version + "\"\nPRETTY_NAME=\"Test " + tc.id + "\"\n"
			if err := os.WriteFile(path, []byte(body), 0600); err != nil { t.Fatal(err) }
			host := parseRelease(path)
			if !host.Supported || host.ID != tc.id || host.VersionID != tc.version {
				t.Fatalf("unexpected host result: %+v", host)
			}
		})
	}
}

func TestParseReleaseRejectsUnsupportedDistribution(t *testing.T) {
	path := filepath.Join(t.TempDir(), "os-release")
	if err := os.WriteFile(path, []byte("ID=fedora\nVERSION_ID=41\n"), 0600); err != nil { t.Fatal(err) }
	if host := parseRelease(path); host.Supported { t.Fatalf("unsupported distribution reported as supported: %+v", host) }
}
