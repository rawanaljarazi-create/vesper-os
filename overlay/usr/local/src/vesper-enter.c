/*
 * vesper-enter — pivot into a container root, drop host-dangerous
 * capabilities, optionally setuid, and exec the guest command.
 *
 * pivot_root (not chroot) is required so an unprivileged guest can
 * clone(CLONE_NEWUSER): many kernels deny that syscall in a chroot.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <grp.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <linux/capability.h>

#ifndef CAP_BPF
#define CAP_BPF 39
#endif
#ifndef CAP_PERFMON
#define CAP_PERFMON 38
#endif
#ifndef CAP_CHECKPOINT_RESTORE
#define CAP_CHECKPOINT_RESTORE 40
#endif

static void die(const char *msg)
{
	fprintf(stderr, "vesper-enter: %s: %s\n", msg, strerror(errno));
	exit(127);
}

static int cap_from_name(const char *n)
{
	if (n[0] == '-')
		n++;
	if (strncmp(n, "cap_", 4) == 0)
		n += 4;
	if (strcmp(n, "sys_boot") == 0) return CAP_SYS_BOOT;
	if (strcmp(n, "sys_module") == 0) return CAP_SYS_MODULE;
	if (strcmp(n, "sys_rawio") == 0) return CAP_SYS_RAWIO;
	if (strcmp(n, "sys_time") == 0) return CAP_SYS_TIME;
	if (strcmp(n, "syslog") == 0) return CAP_SYSLOG;
	if (strcmp(n, "mknod") == 0) return CAP_MKNOD;
	if (strcmp(n, "mac_admin") == 0) return CAP_MAC_ADMIN;
	if (strcmp(n, "mac_override") == 0) return CAP_MAC_OVERRIDE;
	if (strcmp(n, "net_admin") == 0) return CAP_NET_ADMIN;
	if (strcmp(n, "bpf") == 0) return CAP_BPF;
	if (strcmp(n, "perfmon") == 0) return CAP_PERFMON;
	if (strcmp(n, "sys_admin") == 0) return CAP_SYS_ADMIN;
	if (strcmp(n, "sys_chroot") == 0) return CAP_SYS_CHROOT;
	if (strcmp(n, "sys_ptrace") == 0) return CAP_SYS_PTRACE;
	if (strcmp(n, "net_raw") == 0) return CAP_NET_RAW;
	if (strcmp(n, "setuid") == 0) return CAP_SETUID;
	if (strcmp(n, "setgid") == 0) return CAP_SETGID;
	if (strcmp(n, "dac_override") == 0) return CAP_DAC_OVERRIDE;
	if (strcmp(n, "dac_read_search") == 0) return CAP_DAC_READ_SEARCH;
	return -1;
}

static void drop_caps(const char *list)
{
	char *buf, *tok, *save = NULL;
	if (!list || !list[0])
		return;
	buf = strdup(list);
	if (!buf)
		die("strdup");
	for (tok = strtok_r(buf, ",", &save); tok; tok = strtok_r(NULL, ",", &save)) {
		int cap = cap_from_name(tok);
		if (cap < 0)
			continue;
		if (prctl(PR_CAPBSET_DROP, cap, 0, 0, 0) < 0) {
			/* ignore already-dropped caps */
			if (errno != EPERM && errno != EINVAL)
				fprintf(stderr, "vesper-enter: drop cap %s: %s\n", tok, strerror(errno));
		}
	}
	free(buf);
}

static int parse_groups(const char *s, gid_t *out, int max)
{
	char *buf, *tok, *save = NULL;
	int n = 0;
	if (!s || !s[0])
		return 0;
	buf = strdup(s);
	if (!buf)
		die("strdup");
	for (tok = strtok_r(buf, ",", &save); tok && n < max; tok = strtok_r(NULL, ",", &save)) {
		char *end = NULL;
		unsigned long v = strtoul(tok, &end, 10);
		if (!end || end == tok || *end)
			continue;
		out[n++] = (gid_t)v;
	}
	free(buf);
	return n;
}

int main(int argc, char **argv)
{
	const char *root = NULL;
	const char *drop = NULL;
	const char *groupspec = NULL;
	int have_uid = 0, have_gid = 0, nnp = 0;
	uid_t uid = 0;
	gid_t gid = 0;
	gid_t groups[64];
	int ngroups = 0;
	int i;

	for (i = 1; i < argc; i++) {
		if (strcmp(argv[i], "--") == 0) {
			i++;
			break;
		}
		if (strcmp(argv[i], "--root") == 0 && i + 1 < argc)
			root = argv[++i];
		else if (strncmp(argv[i], "--root=", 7) == 0)
			root = argv[i] + 7;
		else if (strcmp(argv[i], "--drop-caps") == 0 && i + 1 < argc)
			drop = argv[++i];
		else if (strncmp(argv[i], "--drop-caps=", 12) == 0)
			drop = argv[i] + 12;
		else if (strcmp(argv[i], "--uid") == 0 && i + 1 < argc) {
			uid = (uid_t)strtoul(argv[++i], NULL, 10);
			have_uid = 1;
		} else if (strncmp(argv[i], "--uid=", 6) == 0) {
			uid = (uid_t)strtoul(argv[i] + 6, NULL, 10);
			have_uid = 1;
		} else if (strcmp(argv[i], "--gid") == 0 && i + 1 < argc) {
			gid = (gid_t)strtoul(argv[++i], NULL, 10);
			have_gid = 1;
		} else if (strncmp(argv[i], "--gid=", 6) == 0) {
			gid = (gid_t)strtoul(argv[i] + 6, NULL, 10);
			have_gid = 1;
		} else if (strcmp(argv[i], "--groups") == 0 && i + 1 < argc)
			groupspec = argv[++i];
		else if (strncmp(argv[i], "--groups=", 9) == 0)
			groupspec = argv[i] + 9;
		else if (strcmp(argv[i], "--no-new-privs") == 0)
			nnp = 1;
		else {
			fprintf(stderr, "vesper-enter: unknown option: %s\n", argv[i]);
			return 2;
		}
	}
	if (!root || root[0] != '/') {
		fprintf(stderr, "vesper-enter: --root /path is required\n");
		return 2;
	}
	if (i >= argc) {
		fprintf(stderr, "vesper-enter: missing command\n");
		return 2;
	}

	if (chdir(root) < 0)
		die("chdir root");
	if (mkdir(".oldroot", 0700) < 0 && errno != EEXIST)
		die("mkdir .oldroot");
	if (syscall(SYS_pivot_root, ".", ".oldroot") < 0)
		die("pivot_root");
	if (chdir("/") < 0)
		die("chdir /");
	/* Detach the host filesystem so the guest cannot reach it. */
	if (umount2("/.oldroot", MNT_DETACH) < 0)
		fprintf(stderr, "vesper-enter: umount old root: %s\n", strerror(errno));
	rmdir("/.oldroot");

	if (drop)
		drop_caps(drop);
	if (nnp && prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) < 0)
		die("prctl no_new_privs");

	if (groupspec)
		ngroups = parse_groups(groupspec, groups, 64);
	if (have_gid && ngroups == 0) {
		groups[0] = gid;
		ngroups = 1;
	}
	if (have_gid) {
		if (ngroups > 0 && setgroups(ngroups, groups) < 0)
			die("setgroups");
		if (setgid(gid) < 0)
			die("setgid");
	}
	if (have_uid && setuid(uid) < 0)
		die("setuid");

	execvp(argv[i], argv + i);
	/* execvp failed — print the command */
	fprintf(stderr, "vesper-enter: exec %s: %s\n", argv[i], strerror(errno));
	return 127;
}
