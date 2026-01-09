import argparse
import subprocess

REGION = "us-west1"


def build_docker_image(image_name, context_path, env):
    """Build the Docker image."""
    try:
        print(f"Building Docker image: {image_name} for environment: {env}")
        subprocess.run(
            [
                "gcloud",
                "builds",
                "submit",
                context_path,
                "--config",
                f"{env}_cloudbuild.yaml",
            ],
            check=True,
        )
        print(f"Successfully built Docker image: {image_name}")
    except subprocess.CalledProcessError as e:
        print(f"Error building Docker image {image_name}: {e}")
        raise


def deploy_to_cloud_run(image_name, service_name, project_id):
    """Deploy the Docker image to Cloud Run."""
    print(
        f"Deploying {service_name} to Cloud Run in project {project_id} with image: {image_name}"
    )
    try:
        subprocess.run(
            [
                "gcloud",
                "run",
                "deploy",
                service_name,
                "--image",
                image_name,
                "--platform",
                "managed",
                "--region",
                REGION,
                "--project",
                project_id,
                "--cpu",
                "2",
                "--memory",
                "4Gi",
            ],
            check=True,
        )
        print(
            f"Successfully deployed {service_name} to Cloud Run in project {project_id}"
        )
    except subprocess.CalledProcessError as e:
        print(f"Error deploying {service_name} to Cloud Run: {e}")
        raise


def main(image_name, context_path, service_name, env, project_id):
    """Main function to build, push, and deploy the Docker image."""
    try:
        build_docker_image(image_name, context_path, env)
        deploy_to_cloud_run(image_name, service_name, project_id)
    except Exception as e:
        print(f"An error occurred: {e}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Build, push, and deploy a Docker container to Cloud Run."
    )
    parser.add_argument(
        "--image",
        required=True,
        help="The name of the Docker image (including project ID).",
    )
    parser.add_argument(
        "--context", required=True, help="The path to the Docker build context."
    )
    parser.add_argument(
        "--service", required=True, help="The name of the Cloud Run service."
    )
    parser.add_argument(
        "--env", required=True, help="The environment to deploy (dev or prod)."
    )
    parser.add_argument(
        "--project", required=True, help="The GCP project ID to deploy to."
    )  # Add --project flag

    args = parser.parse_args()

    print(args)

    main(args.image, args.context, args.service, args.env, args.project)
