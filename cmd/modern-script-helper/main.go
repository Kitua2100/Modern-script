package main

import (
	"context"
	"flag"
	"fmt"
	"log"
	"os"
	"os/signal"
	"os/user"
	"strconv"
	"syscall"

	"github.com/Kitua2100/Modern-script/internal/privhelper"
)

func resolveUID(value string) (uint32, error) {
	if n, err := strconv.ParseUint(value, 10, 32); err == nil {
		if n == 0 {
			return 0, fmt.Errorf("allowed API UID must not be root")
		}
		return uint32(n), nil
	}
	account, err := user.Lookup(value)
	if err != nil {
		return 0, fmt.Errorf("lookup API user %q: %w", value, err)
	}
	n, err := strconv.ParseUint(account.Uid, 10, 32)
	if err != nil || n == 0 {
		return 0, fmt.Errorf("API user %q must have a non-root numeric UID", value)
	}
	return uint32(n), nil
}

func resolveGID(value string) (int, error) {
	if n, err := strconv.ParseUint(value, 10, 31); err == nil {
		if n == 0 {
			return 0, fmt.Errorf("allowed API GID must be positive")
		}
		return int(n), nil
	}
	group, err := user.LookupGroup(value)
	if err != nil {
		return 0, fmt.Errorf("lookup API group %q: %w", value, err)
	}
	n, err := strconv.ParseUint(group.Gid, 10, 31)
	if err != nil || n == 0 {
		return 0, fmt.Errorf("API group %q must have a positive numeric GID", value)
	}
	return int(n), nil
}

func main() {
	socket := flag.String("socket", "/run/modern-script/helper.sock", "root-owned Unix socket path")
	root := flag.String("root", "", "single managed directory; must be root-owned and not group/world writable")
	apiUser := flag.String("allowed-user", "modern-script", "unprivileged API account allowed to call the helper")
	apiGroup := flag.String("allowed-group", "modern-script-api", "shared API group allowed to connect to the helper socket")
	flag.Parse()

	if *root == "" {
		log.Fatal("a managed root is required")
	}
	if os.Geteuid() != 0 {
		log.Fatal("privileged helper must run as root")
	}
	uid, err := resolveUID(*apiUser)
	if err != nil {
		log.Fatal(err)
	}
	gid, err := resolveGID(*apiGroup)
	if err != nil {
		log.Fatal(err)
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	server := &privhelper.Server{
		Socket: *socket, Root: *root, AllowedUID: uid, AllowedGID: gid,
	}
	if err := server.Serve(ctx); err != nil {
		log.Fatal(err)
	}
}
