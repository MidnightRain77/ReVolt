package com.revolt.gateway.common;

import jakarta.validation.ConstraintValidator;
import jakarta.validation.ConstraintValidatorContext;

/** Applies {@link Vins#problem(String)} as a Bean Validation constraint. */
public class VinValidator implements ConstraintValidator<ValidVin, String> {

  @Override
  public boolean isValid(String value, ConstraintValidatorContext context) {
    var problem = Vins.problem(value);
    if (problem.isEmpty()) {
      return true;
    }
    context.disableDefaultConstraintViolation();
    context.buildConstraintViolationWithTemplate(problem.get()).addConstraintViolation();
    return false;
  }
}
