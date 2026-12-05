package com.masroofy.backend;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.autoconfigure.security.servlet.UserDetailsServiceAutoConfiguration;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;
import org.springframework.scheduling.annotation.EnableScheduling;

@SpringBootApplication(exclude = UserDetailsServiceAutoConfiguration.class)
@ConfigurationPropertiesScan
// Market prices are fetched on a schedule (service/UpdateJob).
@EnableScheduling
public class MasroofyApplication {

    public static void main(String[] args) {
        SpringApplication.run(MasroofyApplication.class, args);
    }
}
