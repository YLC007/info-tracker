package local.tracker;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Set;
import org.springframework.boot.*;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;
import com.xxl.job.core.executor.impl.XxlJobSpringExecutor;
import com.xxl.job.core.context.XxlJobHelper;
import com.xxl.job.core.handler.annotation.XxlJob;

@SpringBootApplication
public class Worker {
    public static void main(String[] args) { SpringApplication.run(Worker.class, args); }

    @Bean
    public XxlJobSpringExecutor executor() {
        var e = new XxlJobSpringExecutor();
        e.setEnabled(true);
        e.setAdminAddresses("http://admin:8080"); e.setAccessToken(System.getenv("XXL_TOKEN"));
        e.setAppname("info-tracker"); e.setAddress("http://executor:9999/");
        e.setPort(9999); e.setTimeout(5); e.setLogPath("/logs"); e.setLogRetentionDays(7);
        return e;
    }

    @XxlJob("collect")
    public void collect() throws Exception {
        var task = XxlJobHelper.getJobParam();
        if (task == null || !Set.of("jobs","flights","all").contains(task)) {
            XxlJobHelper.handleFail("Use jobs, flights or all"); return;
        }
        var proc = new ProcessBuilder("python3","-m","tracker.cli","--config",
            System.getenv().getOrDefault("TRACKER_CONFIG","config/demo.json"),
            "run","--task",task).redirectErrorStream(true).start();
        try (var reader = new BufferedReader(new InputStreamReader(proc.getInputStream(), StandardCharsets.UTF_8))) {
            String line;
            while ((line = reader.readLine()) != null) XxlJobHelper.log("{}",line);
            if (proc.waitFor() != 0) XxlJobHelper.handleFail("Collector failed; see task log");
        } finally { proc.destroyForcibly(); }
    }
}
