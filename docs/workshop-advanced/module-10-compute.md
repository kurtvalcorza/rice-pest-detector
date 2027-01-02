# Module 10. Compute: get a GPU and run a training job (about 30 minutes for one service)

Module 9 passed the compute stage in one step: training ran on hosted GPUs. This module shows where you can get such a GPU, and how to set up, run and shut down a job on nine services. You send the same small training job to a service of your choice, read its result and make sure that nothing keeps running. The slides of Deck 5 (`docs/presentations/5-getting-a-gpu.html`, opened from your clone in a browser) give the overview.

**This page recommends no service.** Services are listed in alphabetical order, and naming them is not an endorsement. There are many others. A service that is missing was not tried here; that is not a judgement. Your organisation may also have GPUs of its own: ask first, because the data then stays where it is.

## Before you start

This module stands on its own. **You need** [Git](../setup.md#git), [`uv`](../setup.md#uv-and-spec-kit), your clone of this repository and an account on **one** service. Most services ask for a payment card or prepaid credit. New accounts on the large clouds often have to ask for GPU access first, which can take from minutes to days.

- **It costs money on most services.** The small job should need well under an hour of GPU time. Set the time limit shown in each section, and set a spending limit or buy a small prepaid balance where the service offers it. A budget email tells you about spending; it does not stop it.
- **Check that your data may go there.** This job uses made-up pictures. For your own data, find out who decides whether it may be copied to another company's machines, and in which country.
- **Keep keys out of Git.** Sign in with the service's own tool. Never put a key or token in a job file, a notebook or a commit.

The commands run from the root of your clone. Words in capitals, such as `BUCKET`, are yours to replace.

## Three kinds of service

| Kind | How it works | Services on this page | What usually goes wrong |
| :-- | :-- | :-- | :-- |
| Notebook | You open a notebook in the browser and attach a GPU | Google Colab | The session ends before training does |
| Job | You send a script; the service starts a machine, runs the script and stops | Amazon SageMaker AI, Azure Machine Learning, Google Vertex AI, Hugging Face Jobs, Kaggle, Modal | No GPU access yet, or a time limit that is too short |
| Rented machine | You get a machine and use it until you delete it | IBM Cloud, Runpod | Nobody deletes it |

Many services offer more than one kind. Kaggle, for example, also has notebooks in the browser; here you send it a script. Whatever the kind, you do the same four things: **get access, send the job, read the result, clean up.**

## Step 1. Try the job on your own computer (5 minutes)

[`gpu_job.py`](../../workshop/advanced/m10/gpu_job.py) trains a small network to tell horizontal stripes from vertical ones. The list of packages is inside the file, so `uv` installs the same ones everywhere. Run it on your CPU first: a mistake found here costs nothing.

```bash
uv run workshop/advanced/m10/gpu_job.py --cpu --out ../agents-practice/advanced-evidence/m10
```

**Expected:** the loss falls from about 0.7 to nearly 0, and the last line starts with `RESULT` and says `"correct_on_new_pictures": 1.0` or close to it. The trained model is in the folder you named.

Now run it without `--cpu`. On a computer without an NVIDIA GPU, and on any Windows or Mac computer, it stops with `No GPU found`. That is on purpose: a job that quietly falls back to the CPU on a rented GPU machine is slow, and you pay for the GPU.

## Step 2. Choose one service

| Service | Kind | GPU in the example | What stops the job by itself |
| :-- | :-- | :-- | :-- |
| [Amazon SageMaker AI](#amazon-sagemaker-ai) | Job | T4, 16 GB | The time limit in the job file; the default is 1 day ([AWS, n.d.-a](https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_StoppingCondition.html)) |
| [Azure Machine Learning](#azure-machine-learning) | Job | T4, 16 GB | The time limit in the job file ([Microsoft, n.d.-a](https://learn.microsoft.com/en-us/azure/machine-learning/reference-yaml-job-command)); a cluster with a minimum of 0 nodes then releases its machine ([Microsoft, n.d.-b](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-create-attach-compute-cluster)) |
| [Google Colab](#google-colab) | Notebook | T4, 16 GB | Colab ends idle sessions; free notebooks run for at most 12 hours, and limits vary ([Google, n.d.-a](https://research.google.com/colaboratory/faq.html)) |
| [Google Vertex AI](#google-vertex-ai) | Job | T4, 16 GB | The timeout in the job file; the default is 7 days ([Google, n.d.-b](https://cloud.google.com/vertex-ai/docs/reference/rest/v1/CustomJobSpec)) |
| [Hugging Face Jobs](#hugging-face-jobs) | Job | T4, 16 GB | The timeout you give; the default is 30 minutes ([Hugging Face, n.d.-a](https://huggingface.co/docs/huggingface_hub/guides/jobs)) |
| [IBM Cloud](#ibm-cloud) | Rented machine | L4, 24 GB | Nothing, unless you set a timer; a stopped machine still pays for storage and its address ([IBM, n.d.-a](https://cloud.ibm.com/docs/vpc?topic=vpc-suspend-billing)) |
| [Kaggle](#kaggle) | Job | Two T4s, 16 GB each; the job uses one | The timeout you give ([Kaggle, n.d.-c](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md)); a GPU session runs for up to 12 hours ([Kaggle, n.d.-a](https://www.kaggle.com/docs/notebooks)), with about 30 GPU hours a week ([Kaggle, n.d.-b](https://www.kaggle.com/docs/efficient-gpu-usage)) |
| [Modal](#modal) | Job | T4, 16 GB | The timeout in the file; the default is 5 minutes ([Modal, n.d.-a](https://modal.com/docs/guide/timeouts)) |
| [Runpod](#runpod) | Rented machine | L4, 24 GB | Only an empty balance ([Runpod, n.d.-a](https://docs.runpod.io/pods/pricing)) |

The limits were read on 2 January 2027. Check them again before you rely on them.

If you have no account anywhere, a browser notebook needs the least set-up. If you already have an account on one of the large clouds, start there: the access you asked for stays useful. Then follow **one** section of step 3.

## Step 3. Set up, run and clean up

Every section ends the same way. **Expected:** the log names the GPU (`GPU: Tesla T4` or `GPU: NVIDIA L4`), and the last line starts with `RESULT`. The first minutes go to starting a machine and downloading PyTorch, not to training; training itself takes a few seconds. Waiting for a free machine comes on top, and can be short or long.

**Tested with.** On 2 January 2027 the small job ended with a `RESULT` line on Amazon SageMaker AI, Azure Machine Learning, Google Colab, Google Vertex AI, Hugging Face Jobs, IBM Cloud, Modal and Runpod, using accounts that already had GPU access. In these tests the file was sent with the job instead of fetched from this repository, and Colab and Runpod were driven by their tools instead of the browser. On Kaggle the run was accepted but was still waiting for a machine when this page was written, so that section is not tested to the end. Making a new account and asking for access were not tested.

Copy the log into `../agents-practice/advanced-evidence/m10/`, and check your notes against the [evidence checklist](evidence-checklist.md#module-10-compute).

On most services the machine itself fetches `gpu_job.py` from this public repository. Your own code can travel the same way if it is public, or be uploaded with the job.

### Amazon SageMaker AI

**Get access**

1. Install the [AWS command-line tool](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) and sign in as a user that is not the account's root user, with `aws configure` or `aws sso login`, whichever your account uses.
2. In the Service Quotas console, look for SageMaker and `ml.g4dn.xlarge for training job usage`. If it is 0, ask for 1 ([AWS, n.d.-b](https://docs.aws.amazon.com/sagemaker/latest/dg/regions-quotas.html)).
3. Make a bucket for the results, with `sagemaker` in its name: `aws s3 mb s3://BUCKET --region us-east-1`.
4. Make an execution role, which is what the machine may do in your account: in the IAM console, **Roles → Create role → AWS service → SageMaker**. The console's default policy reaches only buckets with `sagemaker` in their name ([AWS, n.d.-c](https://docs.aws.amazon.com/sagemaker/latest/dg/sagemaker-roles.html)).

**Send the job.** Copy the job files out of the clone first, so that your account number does not end up in a commit:

```bash
cp -r workshop/advanced/m10 ../agents-practice/m10-job
```

In your copy of [`sagemaker-job.json`](../../workshop/advanced/m10/sagemaker-job.json), fill in `ACCOUNT`, `ROLE` and `BUCKET`. `aws sts get-caller-identity --query Account --output text` prints the account number, and `ROLE` is only the name of the role. Each run needs a new `TrainingJobName`.

```bash
aws sagemaker create-training-job --region us-east-1 --cli-input-json file://../agents-practice/m10-job/sagemaker-job.json
aws sagemaker describe-training-job --region us-east-1 --training-job-name gpu-job-1 --query "[SecondaryStatus, FailureReason, BillableTimeInSeconds]"
```

**Read the result** once the status is `Completed`. In Git Bash on Windows, put `MSYS_NO_PATHCONV=1` in front of the first command, or the log name is changed into a file path.

```bash
aws logs tail /aws/sagemaker/TrainingJobs --region us-east-1 --log-stream-name-prefix gpu-job-1 --since 3h
aws s3 cp s3://BUCKET/gpu-job/gpu-job-1/output/model.tar.gz ../agents-practice/advanced-evidence/m10/
```

**Clean up.** The machine ends with the job. The bucket stays and is charged for what it holds: `aws s3 rb s3://BUCKET --force` deletes it with everything in it.

### Azure Machine Learning

**Get access**

1. Install the [Azure command-line tool](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli), add its machine learning part with `az extension add -n ml` ([Microsoft, n.d.-c](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-configure-cli)) and sign in with `az login`.
2. In Azure Machine Learning studio, open **Quota** and look for the NCASv3_T4 family in your region. GPU families start at 0 cores ([Microsoft, n.d.-d](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-manage-quotas)); the example needs 4. If a region refuses, try another.
3. Make a group, a workspace and a cluster that holds no machine while it is idle. `REGION` is the short name of the region from step 2, such as `eastus`:

```bash
az group create -n gpu-job -l REGION
az ml workspace create -n gpu-job -g gpu-job
az ml compute create -n gpu-t4 --type amlcompute --size Standard_NC4as_T4_v3 --min-instances 0 --max-instances 1 --idle-time-before-scale-down 120 -g gpu-job -w gpu-job
```

**Send the job and read the result.** The file is [`azure-job.yml`](../../workshop/advanced/m10/azure-job.yml). Each run needs a new name after `-n`.

```bash
az ml job create -f workshop/advanced/m10/azure-job.yml -n gpu-job-1 --stream -g gpu-job -w gpu-job
az ml job download -n gpu-job-1 --all --download-path ../agents-practice/advanced-evidence/m10 -g gpu-job -w gpu-job
```

**Clean up.** The cluster releases its machine after two idle minutes, but the workspace and the services made with it stay and can be charged. `az group delete -n gpu-job` deletes the whole group. Use it only if the group holds nothing else.

**If PyTorch finds no GPU,** compare the versions. Azure's T4 machines had an older NVIDIA driver than the other services when we used them, and a PyTorch built for CUDA 13 would not start there. This job uses a CUDA 12.6 build for that reason.

### Google Colab

**Get access.** Sign in at [colab.research.google.com](https://colab.research.google.com) with a Google account. A GPU is not guaranteed, on the free plan least of all.

**Send the job**

1. Open a new notebook and choose **Runtime → Change runtime type → T4 GPU**.
2. Run this cell. It uses the PyTorch that Colab already has.

```text
!curl -fsSLO https://raw.githubusercontent.com/kurtvalcorza/rice-pest-detector/main/workshop/advanced/m10/gpu_job.py
!python gpu_job.py
```

**Read the result** under the cell. Download `outputs/model.pt` from the **Files** panel on the left: the machine and its files are deleted when the session ends.

**Clean up** with **Runtime → Disconnect and delete runtime**. On a paid plan an open session goes on using compute units.

### Google Vertex AI

Google's documentation now lists this service under the name Gemini platform. The commands still say `ai`.

**Get access**

1. Install the [Google Cloud command-line tool](https://cloud.google.com/sdk/docs/install) and make a project with billing.
2. Sign in and turn on the service:

```bash
gcloud auth login
gcloud config set project PROJECT
gcloud services enable aiplatform.googleapis.com
```

3. In the console's **Quotas** page, look for T4 GPUs for custom training in `us-central1`. These are counted separately from the GPUs of Compute Engine ([Google, n.d.-c](https://cloud.google.com/vertex-ai/docs/quotas)). If the limit is 0, ask for 1.

**Send the job and read the result.** The file is [`vertex-job.yaml`](../../workshop/advanced/m10/vertex-job.yaml). The first command prints the name of the job, which ends in its number. The second can stay open after the line `Job completed successfully`: leave it with Ctrl+C, which does not stop a job.

```bash
gcloud ai custom-jobs create --region=us-central1 --display-name=gpu-job --config=workshop/advanced/m10/vertex-job.yaml
gcloud ai custom-jobs stream-logs JOB_NUMBER --region=us-central1
```

**Clean up.** The machine ends with the job. `gcloud ai custom-jobs list --region=us-central1` shows whether one is still running, and `gcloud ai custom-jobs cancel JOB_NUMBER --region=us-central1` stops it. This example does not keep the model. To keep files, write them to a storage bucket, which the job sees under `/gcs/BUCKET` ([Google, n.d.-d](https://cloud.google.com/vertex-ai/docs/training/code-requirements)).

### Hugging Face Jobs

**Get access.** Make an account and add prepaid credit ([Hugging Face, n.d.-b](https://huggingface.co/docs/hub/jobs-quickstart)). Install the tool with `uv tool install huggingface_hub` and sign in with `hf auth login`.

**Send the job and read the result.** The command uploads the file, and the log appears in your terminal.

```bash
hf jobs uv run --flavor t4-small --timeout 15m --python 3.12 workshop/advanced/m10/gpu_job.py
```

**Clean up.** The machine ends with the job, and its files go with it. Ctrl+C stops only the log, not the job: `hf jobs ps` lists what is running and `hf jobs cancel JOB_ID` stops it. To keep files, attach a storage bucket with `-v` ([Hugging Face, n.d.-c](https://huggingface.co/docs/hub/jobs-configuration)).

### IBM Cloud

You rent a whole machine here, so there are more steps. Use a Bash shell (on Windows, Git Bash).

**Get access**

1. Make a pay-as-you-go account and install the [IBM Cloud command-line tool](https://cloud.ibm.com/docs/cli?topic=cli-getting-started).
2. Sign in, add the part for virtual servers ([IBM, n.d.-b](https://cloud.ibm.com/docs/vpc?topic=vpc-set-up-environment)), and make a key and a small network:

```bash
ibmcloud login --sso -r us-south
ibmcloud plugin install vpc-infrastructure
ssh-keygen -t ed25519 -N '' -f ~/.ssh/gpu-job
ibmcloud is key-create gpu-job "@$HOME/.ssh/gpu-job.pub" --key-type ed25519
ibmcloud is vpc-create gpu-job
ibmcloud is subnet-create gpu-job gpu-job --zone us-south-1 --ipv4-address-count 16
```

3. Let only your own computer connect. `vpc-create` printed the name of the default security group; `MY_IP` is your public address, which `curl https://checkip.amazonaws.com` prints.

```bash
ibmcloud is security-group-rule-add GROUP inbound tcp --vpc gpu-job --remote MY_IP --port-min 22 --port-max 22
```

**Rent the machine.** The timer in `--user-data` switches it off after 60 minutes, in case you forget. `MSYS_NO_PATHCONV=1` keeps Git Bash on Windows from changing `/bin/bash` in it into a Windows path; other shells ignore it. Then give it a public address; `ibmcloud is virtual-network-interfaces` lists the `INTERFACE_ID`. The last command prints the address, which the next commands call `ADDRESS`.

```bash
MSYS_NO_PATHCONV=1 ibmcloud is instance-create gpu-job gpu-job us-south-1 gx3-16x80x1l4 gpu-job --image ibm-ubuntu-24-04-5-minimal-amd64-4 --keys gpu-job --user-data $'#!/bin/bash\nshutdown -P +60'
ibmcloud is floating-ip-reserve gpu-job --vni INTERFACE_ID
```

**Send the job.** The image has no NVIDIA driver, and IBM leaves installing it to you ([IBM, n.d.-c](https://cloud.ibm.com/docs/vpc?topic=vpc-managing-gpus)). [`ibm-driver.sh`](../../workshop/advanced/m10/ibm-driver.sh) does it and then shows the GPU.

```bash
scp -i ~/.ssh/gpu-job workshop/advanced/m10/ibm-driver.sh workshop/advanced/m10/gpu_job.py ubuntu@ADDRESS:
ssh -i ~/.ssh/gpu-job ubuntu@ADDRESS "bash ibm-driver.sh"
ssh -i ~/.ssh/gpu-job ubuntu@ADDRESS "curl -LsSf https://astral.sh/uv/install.sh | sh && ~/.local/bin/uv run gpu_job.py"
scp -i ~/.ssh/gpu-job ubuntu@ADDRESS:outputs/model.pt ../agents-practice/advanced-evidence/m10/
```

**Clean up.** Delete the machine **and** its address. Switching the machine off is not enough. The tool asks you to confirm each one. If it refuses to release the address, wait until the machine is gone and try again.

```bash
ibmcloud is instance-delete gpu-job
ibmcloud is floating-ip-release gpu-job
ibmcloud is instances
ibmcloud is floating-ips
ibmcloud is volumes
```

The last three lists must not show anything named `gpu-job`, and no disk that came with it. When the machine is gone, delete the network and the key too:

```bash
ibmcloud is subnet-delete gpu-job --vpc gpu-job
ibmcloud is vpc-delete gpu-job
ibmcloud is key-delete gpu-job
```

### Kaggle

**Get access.** Make an account and verify a phone number, which Kaggle asks for before it gives a GPU or internet access. Install the tool with `uv tool install kaggle` and sign in with `kaggle auth login`.

**Send the job.** Copy the job files out of the clone first:

```bash
cp -r workshop/advanced/m10 ../agents-practice/m10-job
```

In your copy of [`kernel-metadata.json`](../../workshop/advanced/m10/kernel-metadata.json), replace `USERNAME`. The run is private, and uses the PyTorch that Kaggle already has.

```bash
kaggle kernels push -p ../agents-practice/m10-job --accelerator NvidiaTeslaT4 -t 900
kaggle kernels status USERNAME/gpu-job
```

The status can stay at `QUEUED` while Kaggle looks for a machine. `Maximum batch GPU session count of 2 reached` means that two of your GPU runs are already queued or running: wait until one ends.

**Read the result** when the status is `COMPLETE`:

```bash
kaggle kernels logs USERNAME/gpu-job
kaggle kernels output USERNAME/gpu-job -p ../agents-practice/advanced-evidence/m10
```

**Clean up.** The machine ends with the run. `kaggle quota` shows the GPU hours left this week, and `kaggle kernels delete USERNAME/gpu-job` removes the notebook.

### Modal

**Get access.** Make an account, install the tool with `uv tool install modal` and sign in with `modal setup` ([Modal, n.d.-b](https://modal.com/docs/guide)).

**Send the job and read the result.** Modal describes the machine in Python. [`modal_job.py`](../../workshop/advanced/m10/modal_job.py) asks for a T4, sets the time limit and runs `gpu_job.py` on it. The log appears in your terminal.

```bash
modal run workshop/advanced/m10/modal_job.py
```

**Clean up.** The machine ends with the job, and its files go with it. `modal app list` shows what is running. To keep files, write them to a volume and call `commit()` ([Modal, n.d.-c](https://modal.com/docs/guide/volumes)).

### Runpod

You rent a machine here too, and do it all in the browser.

**Get access.** Make an account and add a small prepaid balance. Keep automatic top-up off, so that the balance is also your spending limit.

**Rent the machine** ([Runpod, n.d.-b](https://docs.runpod.io/get-started))

1. Choose **+ New → Pod**. As the template, pick an official Runpod PyTorch one.
2. Under **Compute**, search for `L4`.
3. Leave out the volume disk and the network volume: this job needs neither. Check the price per hour in the summary, then choose **Deploy Pod**. If Runpod answers that the machine does not have the resources, none was free at that moment: try again.

**Send the job.** Open the pod, choose **Connect** and start the web terminal ([Runpod, n.d.-c](https://docs.runpod.io/pods/connect-to-a-pod)):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
~/.local/bin/uv run https://raw.githubusercontent.com/kurtvalcorza/rice-pest-detector/main/workshop/advanced/m10/gpu_job.py
```

**Read the result** in the terminal. To keep the model, copy it off the machine before you go on ([Runpod, n.d.-d](https://docs.runpod.io/pods/storage/transfer-files)).

**Clean up.** Choose **Terminate**, not **Stop**, and check that the pod is gone from the list. A stopped pod still pays for its volume disk, if it has one ([Runpod, n.d.-a](https://docs.runpod.io/pods/pricing)).

## Step 4. Before you send a real job

The small job proves that access, machine and log work. A real one adds five questions:

1. **Does the model fit in the GPU's memory?** Run a few steps at full size first.
2. **How does the data get there?** On most services you pay for the machine during a download, every time. For repeated runs, keep a copy in storage near the machine.
3. **What happens when it breaks at hour five?** Save a checkpoint after each epoch to storage that outlives the machine, and test that the job can resume from it. This repository's [training notebooks](../../README.md#training-on-colab) save theirs to Google Drive.
4. **What will it cost?** Time one epoch, then estimate: price per hour × (set-up + download + epochs × time per epoch). Add one failed try.
5. **What stops it if you forget?** Set a time limit a little above your estimate. On a rented machine, add a timer and delete the machine yourself.

Then look at the service's list of running machines and its billing page, the same day and the day after. Charges can take a day to appear.

## References

Amazon Web Services. (n.d.-a). *StoppingCondition*. Amazon SageMaker API Reference. Retrieved January 2, 2027, from https://docs.aws.amazon.com/sagemaker/latest/APIReference/API_StoppingCondition.html

Amazon Web Services. (n.d.-b). *Supported Regions and quotas*. Amazon SageMaker AI Developer Guide. Retrieved January 2, 2027, from https://docs.aws.amazon.com/sagemaker/latest/dg/regions-quotas.html

Amazon Web Services. (n.d.-c). *How to use SageMaker AI execution roles*. Amazon SageMaker AI Developer Guide. Retrieved January 2, 2027, from https://docs.aws.amazon.com/sagemaker/latest/dg/sagemaker-roles.html

Google. (n.d.-a). *Frequently asked questions*. Google Colab. Retrieved January 2, 2027, from https://research.google.com/colaboratory/faq.html

Google. (n.d.-b). *CustomJobSpec*. Google Cloud documentation. Retrieved January 2, 2027, from https://cloud.google.com/vertex-ai/docs/reference/rest/v1/CustomJobSpec

Google. (n.d.-c). *The Gemini platform quotas and limits*. Google Cloud documentation. Retrieved January 2, 2027, from https://cloud.google.com/vertex-ai/docs/quotas

Google. (n.d.-d). *Prepare training code*. Google Cloud documentation. Retrieved January 2, 2027, from https://cloud.google.com/vertex-ai/docs/training/code-requirements

Hugging Face. (n.d.-a). *Run and manage jobs*. huggingface_hub documentation. Retrieved January 2, 2027, from https://huggingface.co/docs/huggingface_hub/guides/jobs

Hugging Face. (n.d.-b). *Quickstart*. Hugging Face Hub documentation. Retrieved January 2, 2027, from https://huggingface.co/docs/hub/jobs-quickstart

Hugging Face. (n.d.-c). *Configuration*. Hugging Face Hub documentation. Retrieved January 2, 2027, from https://huggingface.co/docs/hub/jobs-configuration

IBM. (n.d.-a). *Suspend billing for VPC*. IBM Cloud Docs. Retrieved January 2, 2027, from https://cloud.ibm.com/docs/vpc?topic=vpc-suspend-billing

IBM. (n.d.-b). *Setting up your API and CLI environment*. IBM Cloud Docs. Retrieved January 2, 2027, from https://cloud.ibm.com/docs/vpc?topic=vpc-set-up-environment

IBM. (n.d.-c). *Managing GPUs and accelerators for VPC*. IBM Cloud Docs. Retrieved January 2, 2027, from https://cloud.ibm.com/docs/vpc?topic=vpc-managing-gpus

Kaggle. (n.d.-a). *Notebooks*. Retrieved January 2, 2027, from https://www.kaggle.com/docs/notebooks

Kaggle. (n.d.-b). *Efficient GPU usage tips*. Retrieved January 2, 2027, from https://www.kaggle.com/docs/efficient-gpu-usage

Kaggle. (n.d.-c). *Kernels commands*. Kaggle CLI documentation. Retrieved January 2, 2027, from https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md

Microsoft. (n.d.-a). *CLI (v2) command job YAML schema*. Microsoft Learn. Retrieved January 2, 2027, from https://learn.microsoft.com/en-us/azure/machine-learning/reference-yaml-job-command

Microsoft. (n.d.-b). *Create an Azure Machine Learning compute cluster*. Microsoft Learn. Retrieved January 2, 2027, from https://learn.microsoft.com/en-us/azure/machine-learning/how-to-create-attach-compute-cluster

Microsoft. (n.d.-c). *Install and set up the CLI (v2)*. Microsoft Learn. Retrieved January 2, 2027, from https://learn.microsoft.com/en-us/azure/machine-learning/how-to-configure-cli

Microsoft. (n.d.-d). *Manage resources and quotas*. Microsoft Learn. Retrieved January 2, 2027, from https://learn.microsoft.com/en-us/azure/machine-learning/how-to-manage-quotas

Modal. (n.d.-a). *Timeouts*. Modal documentation. Retrieved January 2, 2027, from https://modal.com/docs/guide/timeouts

Modal. (n.d.-b). *Introduction*. Modal documentation. Retrieved January 2, 2027, from https://modal.com/docs/guide

Modal. (n.d.-c). *Volumes*. Modal documentation. Retrieved January 2, 2027, from https://modal.com/docs/guide/volumes

Runpod. (n.d.-a). *Pricing*. Runpod documentation. Retrieved January 2, 2027, from https://docs.runpod.io/pods/pricing

Runpod. (n.d.-b). *Deploy your first Pod*. Runpod documentation. Retrieved January 2, 2027, from https://docs.runpod.io/get-started

Runpod. (n.d.-c). *Connection options*. Runpod documentation. Retrieved January 2, 2027, from https://docs.runpod.io/pods/connect-to-a-pod

Runpod. (n.d.-d). *Transfer files*. Runpod documentation. Retrieved January 2, 2027, from https://docs.runpod.io/pods/storage/transfer-files
