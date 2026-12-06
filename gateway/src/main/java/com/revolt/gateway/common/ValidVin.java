package com.revolt.gateway.common;

import jakarta.validation.Constraint;
import jakarta.validation.Payload;
import java.lang.annotation.Documented;
import java.lang.annotation.ElementType;
import java.lang.annotation.Retention;
import java.lang.annotation.RetentionPolicy;
import java.lang.annotation.Target;

/**
 * Validates that a value is a 17-character VIN with a correct ISO 3779 check digit.
 *
 * <p>The violation message is the specific reason ({@link Vins#problem(String)}), so a 400 body
 * tells the appraiser what is wrong with the VIN they typed.
 */
@Documented
@Constraint(validatedBy = VinValidator.class)
@Target({
  ElementType.FIELD,
  ElementType.METHOD,
  ElementType.PARAMETER,
  ElementType.RECORD_COMPONENT
})
@Retention(RetentionPolicy.RUNTIME)
public @interface ValidVin {

  String message() default "invalid VIN";

  Class<?>[] groups() default {};

  Class<? extends Payload>[] payload() default {};
}
