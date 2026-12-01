	{
		int ready[2] = {-1, -1};
		long early = sc4(SYS_pipe2, (long)ready, O_NONBLOCK | O_CLOEXEC, 0, 0);
		if (early >= 0)
			early = sc5(SYS_clone, SIGCHLD, 0, 0, 0, 0);
		if (early == 0) {
			char *early_argv[] = { (char *)"/fx3-early-adb", 0 };
			char *early_env[] = { 0 };
			long r;
			sys_close(ready[0]);
			r = wfd == 17 ? sc3(SYS_fcntl, wfd, 2 /* F_SETFD */, 0)
				      : sc3(SYS_dup3, wfd, 17, 0);
			if (r >= 0)
				r = ready[1] == 18 ? sc3(SYS_fcntl, ready[1], 2 /* F_SETFD */, 0)
						   : sc3(SYS_dup3, ready[1], 18, 0);
			if (r >= 0)
				r = sc3(SYS_execve, (long)early_argv[0],
					(long)early_argv, (long)early_env);
			parent_emit(wfd, "EARLY_ADB_START_FAIL", r, 0, 0);
			sc3(SYS_exit, 127, 0, 0);
		}
		parent_emit(wfd, "EARLY_ADB_FORK", early < 0 ? early : 0,
			    0, early > 0 ? (u64)early : 0);
		if (ready[1] >= 0)
			sys_close(ready[1]);
		if (early > 0) {
			char ack = 0;
			long result = -EAGAIN;
			for (int i = 0; i < 50; ++i) {
				result = sc3(SYS_read, ready[0], (long)&ack, 1);
				if (result != -EAGAIN && result != -EINTR)
					break;
				nsleep_ms(10);
			}
			parent_emit(wfd, "EARLY_ADB_PROBE_ACK",
				    result == 1 && ack == 'P' ? 0 : result < 0 ? result : -EIO, 0, 0);
		}
		if (ready[0] >= 0)
			sys_close(ready[0]);
	}
