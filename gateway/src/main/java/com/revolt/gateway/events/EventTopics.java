package com.revolt.gateway.events;

import org.apache.kafka.clients.admin.NewTopic;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.config.TopicBuilder;

/**
 * The three §10 topics, created at gateway startup when the broker is part of the deployment.
 *
 * <p>Three partitions each, key = VIN, replication factor 1 (single-broker Redpanda). Topic
 * creation is idempotent: Redpanda keeps the widest existing partition count.
 */
@Configuration
@ConditionalOnProperty(name = "revolt.events.enabled", havingValue = "true")
public class EventTopics {

  public static final String EVIDENCE = "battery.evidence";
  public static final String SCORED = "battery.scored";
  public static final String ALERTS = "battery.alerts";

  @Bean
  NewTopic batteryEvidenceTopic() {
    return TopicBuilder.name(EVIDENCE).partitions(3).replicas(1).build();
  }

  @Bean
  NewTopic batteryScoredTopic() {
    return TopicBuilder.name(SCORED).partitions(3).replicas(1).build();
  }

  @Bean
  NewTopic batteryAlertsTopic() {
    return TopicBuilder.name(ALERTS).partitions(3).replicas(1).build();
  }
}
